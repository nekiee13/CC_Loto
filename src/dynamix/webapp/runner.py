# ------------------------
# src/dynamix/webapp/runner.py
# ------------------------
"""
Job runner for the GUI (G4.1): build a CLI command, run it, stream its logs, and stop it.

The GUI never reimplements pipeline logic — it runs the exact same entrypoints the User manual
documents, as subprocesses (``python -u -m <module> <flags>``, unbuffered so logs stream live).
Stdout+stderr are teed straight to a run-scoped log file; the UI tails that file. This module is
Streamlit-free and fully unit-testable.
"""
from __future__ import annotations

import os
import re
import signal
import subprocess
import sys
import time
from collections import deque
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from threading import Lock
from typing import BinaryIO, Dict, List, Literal, Optional, Tuple, TYPE_CHECKING

from dynamix._paths import _repo_root as _resolve_repo_root
from dynamix.progress import decode_progress, is_progress_line
from dynamix.run_audit import ATTEMPT_ENV, confirm_stop, new_attempt_id, output_root

if TYPE_CHECKING:
    from dynamix.webapp.windows_runner import WindowsJobProcess

# action -> module invoked as `python -u -m <module>`
_MODULES: Dict[str, str] = {
    "train_full": "dynamix.stat",
    "train_incremental": "dynamix.stat",
    "forecast": "dynamix.entrypoints.orchestrator",
    "optimize": "dynamix.entrypoints.orchestrator",
    "report": "dynamix.entrypoints.stat_report",
    "single_series": "dynamix.entrypoints.run_cli",
}


_repo_root = partial(_resolve_repo_root, __file__, levels=3, fallback_to_cwd=False)


def _flags_for(action: str, o: Dict[str, object]) -> List[str]:
    """Map an action + options dict to the CLI flags (one spec per action)."""
    if action == "train_full":
        flags = ["--statgrid-export", "full"]
        if o.get("dedupe"):
            flags.append("--statgrid-dedupe")
        if o.get("resume"):
            flags += ["--resume", str(o["resume"])]
        return flags

    if action == "train_incremental":
        flags = ["--resume", str(o.get("resume", "latest")), "--statgrid-export", "incremental"]
        if o.get("dedupe"):
            flags.append("--statgrid-dedupe")
        return flags

    if action == "forecast":
        flags = ["--action", "forecast", "--run-id", str(o.get("run_id", "latest"))]
        if o.get("max_tickets") is not None:
            flags += ["--max-tickets", str(int(o["max_tickets"]))]
        if o.get("seed") is not None:
            flags += ["--seed", str(int(o["seed"]))]
        return flags

    if action == "optimize":
        flags = [
            "--action", "optimize",
            "--run-id", str(o.get("run_id", "latest")),
            "--optimizer", str(o.get("optimizer", "all")),
        ]
        if o.get("max_tickets") is not None:
            flags += ["--max-tickets", str(int(o["max_tickets"]))]
        if o.get("validation") == "walk-forward":
            flags += ["--validation", "walk-forward", "--fold-train-size", str(o["fold_train_size"]),
                      "--fold-eval-size", str(o["fold_eval_size"])]
        if o.get("seed_check") is not None:
            flags += ["--seed-check", str(o["seed_check"])]
        if o.get("seed") is not None:
            flags += ["--seed", str(int(o["seed"]))]
        return flags

    if action == "report":
        flags = ["--checkpoint", str(o.get("checkpoint", "latest"))]
        if o.get("show_multihit"):
            flags.append("--show-multihit")
        if o.get("max_per_hit") is not None:
            flags += ["--max-per-hit", str(int(o["max_per_hit"]))]
        return flags

    if action == "single_series":
        flags: List[str] = []
        if o.get("target"):
            flags += ["--target", str(o["target"])]
        if o.get("horizon") is not None:
            flags += ["--horizon", str(int(o["horizon"]))]
        if o.get("no_window"):
            flags.append("--no-window")
        elif o.get("window") is not None:
            flags += ["--window", str(int(o["window"]))]
        return flags

    raise ValueError(f"unknown action: {action!r}")


def build_command(action: str, options: Optional[Dict[str, object]] = None, *, python: Optional[str] = None) -> List[str]:
    """Build the exact argv the GUI will run for ``action``. Raises ``ValueError`` if unknown."""
    module = _MODULES.get(action)
    if module is None:
        raise ValueError(f"unknown action: {action!r}")
    py = python or sys.executable
    return [py, "-u", "-m", module, *_flags_for(action, options or {})]


@dataclass
class Job:
    proc: subprocess.Popen | WindowsJobProcess
    log_path: Path
    cmd: List[str]
    _logfile: object = field(default=None, repr=False)
    _windows: bool = field(default=False, repr=False)
    stop_result: Optional[StopResult] = field(default=None, init=False)
    lifecycle_error: Optional[str] = field(default=None, init=False)
    audit_attempt_id: Optional[str] = None
    audit_root: Optional[Path] = None
    launched: float = field(default_factory=time.monotonic)
    _audit_stop_lock: object = field(default_factory=Lock, repr=False)


@dataclass(frozen=True)
class StopResult:
    status: Literal["stopped", "already_finished", "unconfirmed"]
    reason: Optional[str] = None


WINDOWS_STOP_TIMEOUT = 5.0


def _audit_launch(cmd: List[str], cwd: Path) -> dict:
    """Reserve correlation for the exact command forms produced by build_command."""
    if cmd[1:4] == ["-u", "-m", "dynamix.stat"]:
        command = "stat"
    elif cmd[1:6] == [
        "-u", "-m", "dynamix.entrypoints.orchestrator", "--action", "optimize",
    ]:
        command = "optimize"
    else:
        return {}
    return dict(audit_attempt_id=new_attempt_id(), audit_root=output_root(command, cwd=cwd), launched=time.monotonic())


def start_job(cmd: List[str], log_path: Path, *, cwd: Optional[Path] = None) -> Job:
    """Start ``cmd`` with run-scoped logs and platform-specific process ownership."""
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    child_cwd = Path(cwd or _repo_root()).resolve()
    audit = _audit_launch(cmd, child_cwd)
    environment = None if not audit else {**os.environ, ATTEMPT_ENV: audit["audit_attempt_id"]}
    if os.name == "nt":
        from dynamix.webapp.windows_runner import WindowsJobProcess

        # The child has its own stdout/stderr handle. Release the parent's copy at launch.
        with log_path.open("w", encoding="utf-8", buffering=1) as logf:
            try:
                proc = WindowsJobProcess(cmd, str(child_cwd), logf, env=environment)
            except OSError as exc:
                raise OSError(f"Could not start the command in an owned Windows Job Object: {exc}") from exc
        return Job(proc=proc, log_path=log_path, cmd=list(cmd), _windows=True, **audit)

    logf = open(log_path, "w", encoding="utf-8", buffering=1)
    kwargs: Dict[str, object] = {}
    if os.name == "posix":
        kwargs["start_new_session"] = True  # new process group for clean stop
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(child_cwd),
            stdout=logf,
            stderr=subprocess.STDOUT,
            text=True,
            env=environment,
            **kwargs,
        )
    except BaseException:
        logf.close()
        raise
    return Job(proc=proc, log_path=log_path, cmd=list(cmd), _logfile=logf, **audit)


def is_running(job: Job) -> bool:
    return returncode(job) is None


def returncode(job: Job) -> Optional[int]:
    if job._windows:
        try:
            code = job.proc.tree_returncode()
        except OSError as exc:
            job.lifecycle_error = str(exc)
            return None
        job.lifecycle_error = None
        return code

    code = job.proc.poll()
    if code is not None and job._logfile is not None:
        job._logfile.close()
        job._logfile = None
    return code


def _record_confirmed_stop(job: Job, exit_code: Optional[int]) -> None:
    if job.audit_root is not None and job.audit_attempt_id is not None:
        with job._audit_stop_lock:
            confirm_stop(job.audit_root, job.audit_attempt_id, time.monotonic() - job.launched, exit_code)


def _confirm_posix_audit_stop(job: Job) -> None:
    if job.audit_attempt_id is None:
        return
    try:
        code = job.proc.wait(timeout=1)
        if code == -signal.SIGTERM:
            try:
                os.killpg(job.proc.pid, 0)
            except ProcessLookupError:
                _record_confirmed_stop(job, code)
    except (OSError, subprocess.TimeoutExpired):
        pass


def stop_job(job: Job) -> Optional[StopResult]:
    """Stop a Windows job with confirmation, or signal the existing POSIX process group."""
    if job._windows:
        try:
            stopped = job.proc.stop(WINDOWS_STOP_TIMEOUT)
            job.stop_result = StopResult("stopped" if stopped else "already_finished")
            if stopped and job.audit_attempt_id is not None:
                _record_confirmed_stop(job, job.proc.poll())
        except OSError as exc:
            job.stop_result = StopResult("unconfirmed", str(exc))
        return job.stop_result

    if is_running(job):
        try:
            if os.name == "posix":
                group = os.getpgid(job.proc.pid)
                os.killpg(group, signal.SIGTERM)
                if group == job.proc.pid:
                    _confirm_posix_audit_stop(job)
            else:
                job.proc.terminate()
        except (ProcessLookupError, PermissionError, OSError):
            try:
                job.proc.terminate()
            except Exception:
                pass
    try:
        if job._logfile is not None:
            job._logfile.close()
    except Exception:
        pass


# Match an ``X/Y`` pair but not one that is part of a ``d/d/d`` run such as a date
# (``30/05/2017``) or a path segment — the lookbehind rejects a leading digit/slash and the
# lookahead rejects a trailing ``/digit``. This keeps a stray date in the log from hijacking the
# fallback below.
_NUM_PAIR = re.compile(r"(?<![\d/])(\d+)\s*/\s*(\d+)(?!\d)(?!\s*/\s*\d)")
_ETA = re.compile(r"eta\s*=\s*([0-9:]+)", re.IGNORECASE)
_FOLD_STAGE = "opt-walk-forward"
_INNER_STAGES = {"opt-greedy", "opt-milp", "opt-bandit", "opt-evo"}
_FOLD_MARKER = "[OPT][walk-forward] progress:"
_STAT_LOG_ENVELOPE = r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2} \[INFO\] stat: "
_CANONICAL = re.compile(
    rf"^(?:{_STAT_LOG_ENVELOPE})?"
    r"(?:\[STAT\](?P<rebuild> Full export rebuild)?|"
    r"\[OPT\]\[(?P<strategy>greedy|milp|bandit|evo|forecast|walk-forward)\]) progress: "
    r"([0-9]+)\s*/\s*([0-9]+)(?![0-9])(?!\s*/\s*[0-9])"
)
_JSON_OUTPUT = re.compile(rf"^\s*(?:{_STAT_LOG_ENVELOPE})?" r'(?:\{|\[\s*(?:["{\[\]\-0-9]|true\b|false\b|null\b))')


@dataclass(frozen=True)
class _Reading:
    stage: str
    pair: tuple[int, int]
    eta: str | None
    structured: bool = False


def _eta_display(seconds: int | float | None) -> str | None:
    if seconds is None:
        return None
    minutes, second = divmod(int(seconds), 60)
    hour, minute = divmod(minutes, 60)
    return f"{hour}:{minute:02d}:{second:02d}" if hour else f"{minute}:{second:02d}"


def _canonical_reading(line: str, eta: str | None) -> _Reading | None:
    match = _CANONICAL.match(line)
    if match is None:
        return None
    rebuild, strategy, current, total = match.groups()
    pair = int(current), int(total)
    if not 0 <= pair[0] <= pair[1] or pair[1] == 0:
        return None
    stage = f"opt-{strategy}" if strategy else "stat-rebuild" if rebuild else "stat"
    return _Reading(stage, pair, eta)


def _newest(reading: _Reading, previous: _Reading | None) -> _Reading:
    if previous is None:
        return reading
    if previous.stage == _FOLD_STAGE and reading.stage in _INNER_STAGES:
        return previous
    # A same-stage legacy copy cannot replace a structured count or its ETA.
    if previous.structured and not reading.structured:
        if (previous.stage, previous.pair) == (reading.stage, reading.pair):
            return previous
    return reading


def _is_human_progress_text(line: str) -> bool:
    return not is_progress_line(line) and "@progress" not in line and not _JSON_OUTPUT.match(line)


def _line_reading(line: str, *, folds_only: bool) -> tuple[_Reading | None, str] | None:
    event = decode_progress(line)
    if event is not None:
        if not folds_only or event.stage == _FOLD_STAGE:
            return _Reading(event.stage, (event.current, event.total), _eta_display(event.eta_s), True), ""
    elif _is_human_progress_text(line) and (not folds_only or _FOLD_MARKER in line):
        eta = next(reversed(_ETA.findall(line)), None)
        return _canonical_reading(line, eta), line
    return None


def _select_progress(lines: Iterable[str], *, folds_only: bool = False) -> tuple[tuple[int, int] | None, str | None]:
    """Choose the latest event by arrival, with independent projections for old logs.

    An outer fold takes precedence over its inner stage. In mixed logs, a
    canonical legacy line can announce the next phase or count before its
    structured record arrives. Counts and ETA share that selection.
    """
    typed = False
    current: _Reading | None = None
    legacy_fold = legacy_progress = legacy_pair = None
    legacy_text = []
    for line in lines:
        sample = _line_reading(line, folds_only=folds_only)
        if sample is None:
            if not typed and not folds_only:
                legacy_text.append("\x00")  # Do not join an ETA token across ignored output.
            continue
        reading, human = sample
        if reading is not None:
            typed |= reading.structured
            current = _newest(reading, current)
        if not typed:
            if not folds_only:
                legacy_text.append(human)
            last = next(reversed(_NUM_PAIR.findall(human)), None)
            if last is not None:
                legacy_pair = (int(last[0]), int(last[1]))
                if "progress" in human.lower():
                    legacy_progress = legacy_pair
                    if "[OPT][walk-forward]" in human:
                        legacy_fold = legacy_pair
    if typed and current is not None:
        return current.pair, current.eta
    return legacy_fold or legacy_progress or legacy_pair, next(reversed(_ETA.findall("".join(legacy_text))), None)


def parse_progress(text: str) -> Optional[Tuple[int, int]]:
    """Return the selected CLI progress pair, using legacy text for older logs."""
    return _select_progress(text.splitlines(keepends=True))[0] if text else None


def parse_eta(text: str) -> Optional[str]:
    """Return the selected CLI ETA as M:SS or H:MM:SS when available."""
    return _select_progress(text.splitlines(keepends=True))[1] if text else None


def _reverse_log_lines(stream: BinaryIO) -> Iterator[str]:
    """Read backwards in blocks, keeping terminators and UTF-8 bytes intact."""
    position = stream.seek(0, os.SEEK_END)
    remainder = b""
    terminated = False
    while position:
        size = min(position, 8192)
        position -= size
        stream.seek(position)
        parts = (stream.read(size) + remainder).split(b"\n")
        remainder = parts[0]
        for part in reversed(parts[1:]):
            if terminated or part:
                line = part + b"\n" if terminated else part
                yield from line.decode("utf-8", errors="replace").splitlines(keepends=True)[::-1]
            terminated = True
    if terminated or remainder:
        line = remainder + b"\n" if terminated else remainder
        yield from line.decode("utf-8", errors="replace").splitlines(keepends=True)[::-1]


def _recent_lines(stream: BinaryIO, n: int) -> Iterable[str]:
    lines = []
    if n > 0:
        human_count = 0
        for line in _reverse_log_lines(stream):
            lines.append(line)
            if not is_progress_line(line):
                human_count += 1
                if human_count == n:
                    break
    return reversed(lines)


def _log_view(log_path: Path, n_lines: int, *, folds_only: bool) -> tuple[tuple[int, int] | None, str | None, str]:
    visible: deque[str] = deque(maxlen=max(0, n_lines))

    def display(lines: Iterable[str]) -> Iterator[str]:
        for line in lines:
            if not is_progress_line(line):
                visible.extend(line.splitlines())
            yield line

    try:
        with Path(log_path).open("rb") as stream:
            lines = (
                line for raw in stream for line in raw.decode("utf-8", errors="replace").splitlines(keepends=True)
            ) if folds_only else _recent_lines(stream, n_lines)
            progress, eta = _select_progress(display(lines), folds_only=folds_only)
    except OSError:
        return None, None, ""
    return progress, None if folds_only else eta, "\n".join(visible)


def job_view(job: Job, *, stopped: bool = False, n_lines: int = 200) -> Dict[str, object]:
    """Pure view-model for the live panel: the job's state + progress + tail text.

    ``state`` is one of ``running`` | ``stopped`` | ``done`` | ``failed``. Keeping this
    Streamlit-free means the UI panel is a testable mapping over it. Windows
    can also report stop_unconfirmed while its job remains available for retry.
    """
    code = returncode(job)
    prog, eta, text = _log_view(job.log_path, n_lines, folds_only="walk-forward" in job.cmd)
    stop_status = job.stop_result.status if job.stop_result is not None else None
    confirmed_stop = stop_status == "stopped" if job._windows else stopped
    if job._windows and stop_status == "unconfirmed":
        state = "stop_unconfirmed"
    elif code is None:
        state = "running"
    elif confirmed_stop:
        state = "stopped"
    else:
        state = "done" if code == 0 else "failed"
    return {"state": state, "progress": prog, "eta": eta, "returncode": code, "text": text,
            "stop_status": stop_status,
            "stop_error": job.stop_result.reason if job.stop_result is not None else None,
            "lifecycle_error": job.lifecycle_error}


def tail(log_path: Path, n: Optional[int]) -> List[str]:
    """Return the last ``n`` human-readable lines (empty if missing/unreadable)."""
    log_path = Path(log_path)
    if not log_path.exists():
        return []
    try:
        lines = [
            line.splitlines()[0]
            for line in log_path.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)
            if not is_progress_line(line)
        ]
    except Exception:
        return []
    if n is None:
        return lines
    return lines[-int(n):] if n > 0 else []
