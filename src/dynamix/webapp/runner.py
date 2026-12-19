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
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Dict, List, Literal, Optional, Tuple, TYPE_CHECKING

from dynamix._paths import _repo_root as _resolve_repo_root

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


@dataclass(frozen=True)
class StopResult:
    status: Literal["stopped", "already_finished", "unconfirmed"]
    reason: Optional[str] = None


WINDOWS_STOP_TIMEOUT = 5.0


def start_job(cmd: List[str], log_path: Path, *, cwd: Optional[Path] = None) -> Job:
    """Start ``cmd`` with run-scoped logs and platform-specific process ownership."""
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        from dynamix.webapp.windows_runner import WindowsJobProcess

        # The child has its own stdout/stderr handle. Release the parent's copy at launch.
        with log_path.open("w", encoding="utf-8", buffering=1) as logf:
            try:
                proc = WindowsJobProcess(cmd, str(cwd or _repo_root()), logf)
            except OSError as exc:
                raise OSError(f"Could not start the command in an owned Windows Job Object: {exc}") from exc
        return Job(proc=proc, log_path=log_path, cmd=list(cmd), _windows=True)

    logf = open(log_path, "w", encoding="utf-8", buffering=1)
    kwargs: Dict[str, object] = {}
    if os.name == "posix":
        kwargs["start_new_session"] = True  # new process group for clean stop
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(cwd or _repo_root()),
            stdout=logf,
            stderr=subprocess.STDOUT,
            text=True,
            **kwargs,
        )
    except BaseException:
        logf.close()
        raise
    return Job(proc=proc, log_path=log_path, cmd=list(cmd), _logfile=logf)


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


def stop_job(job: Job) -> Optional[StopResult]:
    """Stop a Windows job with confirmation, or signal the existing POSIX process group."""
    if job._windows:
        try:
            stopped = job.proc.stop(WINDOWS_STOP_TIMEOUT)
            job.stop_result = StopResult("stopped" if stopped else "already_finished")
        except OSError as exc:
            job.stop_result = StopResult("unconfirmed", str(exc))
        return job.stop_result

    if is_running(job):
        try:
            if os.name == "posix":
                os.killpg(os.getpgid(job.proc.pid), signal.SIGTERM)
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


def parse_progress(text: str) -> Optional[Tuple[int, int]]:
    """Extract ``(current, total)`` progress from CLI log text.

    Prefers the **last** line that mentions "progress" (every long-running stage emits a canonical
    ``… progress: X/Y …`` line, so the newest one reflects the current stage). Falls back to the
    last plain ``X/Y`` seen. Date-like ``d/d/d`` pairs are ignored. Returns ``None`` if no numeric
    pair is present.
    """
    if not text:
        return None
    progress_hit: Optional[Tuple[int, int]] = None
    fold_hit: Optional[Tuple[int, int]] = None
    any_hit: Optional[Tuple[int, int]] = None
    for line in text.splitlines():
        m = None
        for m in _NUM_PAIR.finditer(line):
            pass  # keep last match on the line
        if m is None:
            continue
        pair = (int(m.group(1)), int(m.group(2)))
        any_hit = pair
        if "progress" in line.lower():
            progress_hit = pair
            if "[OPT][walk-forward]" in line:
                fold_hit = pair
    return fold_hit or progress_hit or any_hit


def job_view(job: Job, *, stopped: bool = False, n_lines: int = 200) -> Dict[str, object]:
    """Pure view-model for the live panel: the job's state + progress + tail text.

    ``state`` is one of ``running`` | ``stopped`` | ``done`` | ``failed``. Keeping this
    Streamlit-free means the UI panel is a testable mapping over it. Windows
    can also report stop_unconfirmed while its job remains available for retry.
    """
    code = returncode(job)
    if "walk-forward" in job.cmd:
        # A long inner stage can push the fold marker outside the displayed tail.
        lines = tail(job.log_path, None)
        markers = (line for line in lines if "[OPT][walk-forward] progress:" in line)
        prog = parse_progress("\n".join(markers))
        text = "\n".join(lines[-n_lines:] if n_lines > 0 else [])
    else:
        text = "\n".join(tail(job.log_path, n_lines))
        prog = parse_progress(text)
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
    return {"state": state, "progress": prog, "returncode": code, "text": text,
            "stop_status": stop_status,
            "stop_error": job.stop_result.reason if job.stop_result is not None else None,
            "lifecycle_error": job.lifecycle_error}


_ETA = re.compile(r"eta\s*=\s*([0-9:]+)", re.IGNORECASE)


def parse_eta(text: str) -> Optional[str]:
    """Extract the last ``eta=HH:MM:SS`` (or ``M:SS``) from CLI progress lines, or ``None``."""
    if not text:
        return None
    last: Optional[str] = None
    for m in _ETA.finditer(text):
        last = m.group(1)
    return last


def tail(log_path: Path, n: Optional[int]) -> List[str]:
    """Return the last ``n`` lines of ``log_path`` (empty list if missing/unreadable)."""
    log_path = Path(log_path)
    if not log_path.exists():
        return []
    try:
        lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception:
        return []
    if n is None:
        return lines
    return lines[-int(n):] if n > 0 else []
