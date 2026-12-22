"""Read and validate the safe download fields in local run audits."""

from __future__ import annotations

import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath, PureWindowsPath

from dynamix.health import CORE, FAMILIES, MODEL_FAMILIES
from dynamix.run_audit import artifact_id, output_root
from opt.opt_config import ALL_OPTIMIZERS


COMMANDS = ("stat", "optimize")
_STATUSES = ("running", "success", "failed", "stopped")
_ATTEMPT_ID = re.compile(r"[a-f0-9]{32}")
_MAX_AUDIT_BYTES = 64 * 1024
_INSTALLATION_STATUS = ("installed", "missing", "failed")
_FAMILIES = (*MODEL_FAMILIES, "Naive", "Analytic")
_STAGES = (
    "environment", "setup", "load_input", "validate_history", "backtest", "export_replay",
    "load_grid", "plan", "load_state", "fit", "strategies", "report",
)


def _choice(*allowed):
    return lambda value: value if isinstance(value, str) and value in allowed else None


def _matches(pattern):
    return lambda value: value if isinstance(value, str) and re.fullmatch(pattern, value) else None


def _project(record, rules):
    if not isinstance(record, dict):
        return None
    return {key: validate(record[key]) for key, validate in rules.items() if key in record}


def _count(value):
    return value if type(value) is int and value >= 0 else None


def _seconds(value):
    try:
        if type(value) in (float, int) and value >= 0 and math.isfinite(value):
            return value
    except OverflowError:
        pass
    return None


def _utc(value):
    if not isinstance(value, str) or len(value) > 40:
        return None
    try:
        timestamp = datetime.fromisoformat(value)
        if timestamp.utcoffset() is not None:
            return timestamp.astimezone(timezone.utc).isoformat(timespec="microseconds")
    except (ValueError, OverflowError):
        pass
    return None


def _input_path(value):
    if not isinstance(value, str) or not value.isprintable() or "\\" in value or ":" in value:
        return None
    windows = PureWindowsPath(value)
    path = PurePosixPath(value)
    if not path.parts or path.is_absolute() or windows.drive or ".." in path.parts:
        return None
    return path.as_posix()


def _choices(value, allowed):
    if not isinstance(value, list):
        return None
    return list(dict.fromkeys(item for item in value if isinstance(item, str) and item in allowed))


def _artifact(value):
    return artifact_id(value) if isinstance(value, str) else None


_version = _matches(r"[0-9]+(?:\.[0-9]+)*(?:(?:a|b|rc|\.post|\.dev)[0-9]+)?(?:\+[a-zA-Z0-9._-]+)?|unknown")
_digest = _matches(r"[a-f0-9]{64}")
_ARGUMENTS = {
    "resume": lambda value: value if type(value) is bool else None,
    "export": _choice("none", "incremental", "full"),
    "dedupe": lambda value: value if type(value) is bool else None,
    "warmup": _count, "workers": _count,
    "optimizer": _choice("all", *sorted(ALL_OPTIMIZERS)),
    "validation": _choice("single-split", "walk-forward"), "control": _choice("permutation"),
    "max_tickets": _count, "fold_train_size": _count, "fold_eval_size": _count, "seed_check": _count,
}
_DEPENDENCY = {"status": _choice(*_INSTALLATION_STATUS), "version": _version}
_ENVIRONMENT = {
    "python": _version, "os": _matches(r"win32|darwin|linux|cygwin|aix|freebsd[0-9]*"),
    "package_version": _version, "git_sha": _matches(r"[a-f0-9]{40}(?:[a-f0-9]{24})?|unknown"),
    "dependencies": lambda value: _project(value, {name: lambda entry: _project(entry, _DEPENDENCY) for name in CORE}),
    "capabilities": lambda value: _project(value, {name: _choice(*_INSTALLATION_STATUS) for name in FAMILIES}),
    "health_data_status": _choice("valid", "missing", "invalid", "insufficient_history", "unverified"),
    "health_output_status": _choice("writable", "unwritable"),
}
_FAILURE = {
    "category": _choice("exception", "exit", "input_load", "insufficient_history", "interrupted", "resume_refused"),
    "stage": _choice(*_STAGES),
    "exception_type": _choice(
        "ValueError", "TypeError", "RuntimeError", "OSError", "IOError", "FileNotFoundError", "PermissionError",
        "KeyboardInterrupt", "SystemExit", "ResumeHistoryError", "ParserError", "EmptyDataError", "KeyError",
        "UnicodeDecodeError", "OverflowError", "TimeoutError", "WorkerError",
    ),
}
_FIELDS = {
    "schema_version": _count, "attempt_id": _matches(_ATTEMPT_ID),
    "command": _choice(*COMMANDS), "started_utc": _utc, "ended_utc": _utc, "status": _choice(*_STATUSES),
    "duration_seconds": _seconds, "warning_count": _count,
    "exit_code": lambda value: value if type(value) is int else None,
    "stages": lambda value: _project(value, dict.fromkeys(_STAGES, _seconds)),
    "arguments": lambda value: _project(value, _ARGUMENTS),
    "environment": lambda value: _project(value, _ENVIRONMENT),
    "failure": lambda value: _project(value, _FAILURE),
    "draw_input": lambda value: _project(value, {"path": _input_path, "sha256": _digest, "rows": _count, "columns": _count}),
    "grid_input": lambda value: _project(value, {"run_id": _artifact, "sha256": _digest, "rows": _count}),
    "logical_run_id": _artifact,
    "selected_families": lambda value: _choices(value, _FAMILIES),
    "observed_families": lambda value: _choices(value, _FAMILIES),
    "strategies": lambda value: _choices(value, ALL_OPTIMIZERS),
    "grid_rows": _count, "work_units": _count,
}


def _read_attempt(folder: Path, commands: set[str]) -> dict | None:
    path = folder / "audit.json"
    try:
        if path.resolve(strict=True) != path or not path.is_file():
            return None
        with path.open("rb") as stream:
            data = stream.read(_MAX_AUDIT_BYTES + 1)
        if len(data) > _MAX_AUDIT_BYTES:
            return None
        record = _project(json.loads(data), _FIELDS)
    except (OSError, ValueError, RuntimeError):
        return None
    if (record is None or record.get("schema_version", 1) != 1 or record.get("attempt_id") != folder.name
            or record.get("command") not in commands or not record.get("started_utc") or not record.get("status")):
        return None
    return record


def _audit_directories(cwd: Path) -> tuple[dict[Path, set[str]], int]:
    directories: dict[Path, set[str]] = {}
    unreadable = 0
    for command in COMMANDS:
        # The configured output root may itself be linked. Keep audit files under
        # that resolved root and reject links within the audit directory.
        try:
            directory = output_root(command, cwd=cwd).resolve() / "Audits"
        except (OSError, ValueError, RuntimeError):
            unreadable += 1
            continue
        directories.setdefault(directory, set()).add(command)
    return directories, unreadable


def _attempt_folders(directory: Path) -> tuple[list[Path], int]:
    try:
        if directory.resolve() == directory:
            return [folder for folder in directory.iterdir() if _ATTEMPT_ID.fullmatch(folder.name)], 0
    except FileNotFoundError:
        return [], 0
    except (OSError, RuntimeError):
        pass
    return [], 1


def read_history(cwd: Path) -> tuple[list[dict], int]:
    """Return validated attempts and a count of unreadable entries, without copying their paths."""
    records: dict[str, dict] = {}
    directories, unreadable = _audit_directories(cwd)
    for directory, commands in directories.items():
        folders, errors = _attempt_folders(directory)
        unreadable += errors
        for folder in folders:
            record = _read_attempt(folder, commands)
            if record is None:
                unreadable += 1
                continue
            attempt_id = record["attempt_id"]
            previous = records.get(attempt_id)
            if previous is None or (record.get("ended_utc") or "") > (previous.get("ended_utc") or ""):
                records[attempt_id] = record
    return list(records.values()), unreadable


def latest_attempts(history: list[dict]) -> dict[str, dict]:
    latest = {}
    for record in sorted(history, key=lambda record: (record["started_utc"], record["attempt_id"])):
        latest[record["command"]] = record
    return latest


def download_bytes(record: dict) -> bytes:
    return (json.dumps(record, indent=2, allow_nan=False) + "\n").encode("utf-8")
