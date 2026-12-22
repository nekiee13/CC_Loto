"""Rebuild the runtime trend CSV from retained terminal audits."""

from __future__ import annotations

import csv
import errno
import os
import re
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from io import StringIO
from math import isfinite
from pathlib import Path
from statistics import median

from dynamix.atomic_output import write_atomic_text
from dynamix.run_audit import output_root
from dynamix.webapp import audit_results


TERMINAL_STATUSES = frozenset({"success", "failed", "stopped"})
TREND_COLUMNS = (
    "attempt_id", "command", "status", "started_utc", "ended_utc", "duration_seconds", "grid_rows",
    "warning_count", "work_units",
)
STAGE_COLUMNS = tuple(f"{stage}_seconds" for stage in audit_results._STAGES)


def _lock_file(handle) -> None:
    if os.name == "nt":
        import msvcrt

        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)


@contextmanager
def _publication_lock(path: Path, timeout: float):
    # Keep one stable lock file. Closing its handle releases the OS lock,
    # including when the process dies in the middle of a rebuild.
    with path.open("a+b") as handle:
        deadline = time.monotonic() + timeout
        while True:
            try:
                _lock_file(handle)
            except OSError as exc:
                if exc.errno not in (errno.EACCES, errno.EAGAIN):
                    raise
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("Run trend publication lock is busy") from exc
                time.sleep(min(0.025, remaining))
            else:
                break
        yield


def eligible_attempts(history: list[dict]) -> list[dict]:
    return sorted(
        (record for record in history if record["status"] in TERMINAL_STATUSES),
        key=lambda record: (record["started_utc"], record["attempt_id"]),
    )


def _csv_text(records: list[dict]) -> str:
    data = StringIO(newline="")
    writer = csv.writer(data, lineterminator="\n")
    writer.writerow((*TREND_COLUMNS, *STAGE_COLUMNS))
    for record in records:
        stages = record.get("stages") or {}
        writer.writerow([*(record.get(key) for key in TREND_COLUMNS),
                         *(stages.get(stage) for stage in audit_results._STAGES)])
    return data.getvalue()


def reconcile(cwd: Path, *, timeout: float = 2.0) -> list[dict]:
    """Publish the current terminal attempts from both configured audit roots.

    Hold the lock throughout discovery and replacement so a delayed publisher
    cannot overwrite a newer publisher's snapshot. Always discover again on
    reconciliation to recover any terminal audit left by an interrupted writer.
    """
    root = output_root("stat", cwd=cwd)
    destination = root / "trends.csv"
    if not any((output_root(command, cwd=cwd) / "Audits").is_dir() for command in audit_results.COMMANDS):
        return []
    root.mkdir(parents=True, exist_ok=True)
    with _publication_lock(root / ".trends.lock", timeout):
        history, _ = audit_results.read_history(cwd)
        records = eligible_attempts(history)
        if records or destination.exists():
            content = _csv_text(records)
            try:
                unchanged = destination.read_text(encoding="utf-8") == content
            except (FileNotFoundError, UnicodeError):
                unchanged = False
            if not unchanged:
                write_atomic_text(destination, content)
        return records


def publish_for_attempt(audit_path: Path, command: str, *, cwd: Path) -> None:
    """Refresh the shared trend only for an audit visible in the command's GUI root."""
    configured = output_root(command, cwd=cwd) / "Audits"
    if audit_path.parent.parent.resolve() == configured.resolve():
        reconcile(cwd)


def _chart_point(row: dict) -> dict | None:
    attempt_id = row.get("attempt_id") or ""
    command, status = row.get("command"), row.get("status")
    if not re.fullmatch(r"[a-f0-9]{32}", attempt_id) or command not in audit_results.COMMANDS or status not in TERMINAL_STATUSES:
        return None
    try:
        started = datetime.fromisoformat(row["started_utc"])
        seconds = float(row["duration_seconds"])
        if started.utcoffset() is None:
            return None
        started = started.astimezone(timezone.utc)
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    if not isfinite(seconds) or seconds < 0:
        return None
    return dict(attempt_id=attempt_id, command=command, status=status, started_utc=started, duration_seconds=seconds)


def chart_points(cwd: Path) -> list[dict]:
    """Read the safe chart fields from the published CSV, omitting unusable rows."""
    destination = output_root("stat", cwd=cwd) / "trends.csv"
    points = {}
    try:
        with destination.open(encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream):
                point = _chart_point(row)
                if point is not None:
                    points.setdefault(point["attempt_id"], point)
    except FileNotFoundError:
        return []
    return sorted(points.values(), key=lambda point: (point["started_utc"], point["attempt_id"]))


@dataclass(frozen=True)
class Slowdown:
    median_seconds: float
    attempt_ids: tuple[str, ...]


def _comparison_key(record: dict) -> tuple | None:
    args = record.get("arguments") or {}
    command = record["command"]
    resume = args.get("resume")
    families = record.get("selected_families" if command == "stat" else "observed_families")
    if type(resume) is not bool or not families:
        return None
    if command == "stat":
        return command, resume, tuple(sorted(families)), args.get("export"), args.get("dedupe")
    strategies = record.get("strategies")
    validation = args.get("validation")
    if not strategies or validation is None:
        return None
    return (command, resume, tuple(sorted(families)), tuple(sorted(strategies)), validation, args.get("control"),
            args.get("fold_train_size"), args.get("fold_eval_size"), args.get("seed_check"), args.get("max_tickets"))


def _comparable(previous: dict, target: dict, key: tuple, workload: int) -> bool:
    previous_work = previous.get("work_units")
    ended = previous.get("ended_utc")
    return (
        previous["attempt_id"] != target["attempt_id"] and previous["status"] == "success"
        and ended is not None and previous["started_utc"] <= ended < target["started_utc"]
        and previous.get("duration_seconds") is not None and previous_work is not None
        and abs(previous_work - workload) * 10 <= workload
        and _comparison_key(previous) == key
    )


def slowdown_warning(target: dict, history: list[dict]) -> Slowdown | None:
    workload = target.get("work_units")
    duration = target.get("duration_seconds")
    key = _comparison_key(target)
    if target["status"] != "success" or not workload or duration is None or key is None:
        return None
    candidates = [record for record in history if _comparable(record, target, key, workload)]
    candidates.sort(key=lambda record: (record["started_utc"], record["attempt_id"]), reverse=True)
    if len(candidates) < 5:
        return None
    comparison = candidates[:5]
    baseline = median(record["duration_seconds"] for record in comparison)
    if duration <= 2 * baseline:
        return None
    return Slowdown(baseline, tuple(record["attempt_id"] for record in comparison))
