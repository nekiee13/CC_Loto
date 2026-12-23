"""Structured progress shared by command output and GUI consumers.

A record is an ASCII-compatible UTF-8 line beginning with `@progress `,
followed by one JSON object and LF (CRLF is also accepted). Stat logging
adds its usual timestamp, INFO level and stat logger name before the marker.
The object has an enumerated stage, integer current and total with
0 <= current <= total and total > 0, and optional finite nonnegative eta_s
in seconds. An omitted ETA means unavailable. Counts describe stage work;
even current == total carries no process outcome.

The schema is closed. Introducing a field or stage is a protocol change
that requires a compatible consumer update.
"""

from __future__ import annotations

import json
import math
import re
import sys
from dataclasses import dataclass
from logging import INFO, Logger
from threading import Lock


_MARKER = "@progress "
_STAT_PREFIX = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2} \[INFO\] stat: ")
_STAGES = frozenset({
    "stat", "stat-rebuild", "opt-greedy", "opt-milp", "opt-bandit", "opt-evo",
    "opt-walk-forward", "opt-forecast", "tk-forecast",
})
_REQUIRED = {"stage", "current", "total"}
_STDOUT_LOCK = Lock()


@dataclass(frozen=True)
class ProgressEvent:
    stage: str
    current: int
    total: int
    eta_s: int | float | None = None


def _validate(event: ProgressEvent) -> None:
    if type(event.stage) is not str or event.stage not in _STAGES:
        raise ValueError("unknown progress stage")
    if type(event.current) is not int or type(event.total) is not int:
        raise ValueError("progress counts must be integers")
    if event.total <= 0 or not 0 <= event.current <= event.total:
        raise ValueError("progress counts must satisfy 0 <= current <= total and total > 0")
    eta = event.eta_s
    if eta is None:
        return
    if type(eta) not in (int, float) or eta < 0 or (type(eta) is float and not math.isfinite(eta)):
        raise ValueError("progress ETA must be finite nonnegative seconds")


def format_progress(stage: str, current: int, total: int, eta_s: int | float | None = None) -> str:
    """Return one deterministic, newline-terminated record without writing it."""
    event = ProgressEvent(stage, current, total, eta_s)
    _validate(event)
    fields: dict[str, str | int | float] = {"stage": stage, "current": current, "total": total}
    if eta_s is not None:
        fields["eta_s"] = eta_s
    return _MARKER + json.dumps(fields, allow_nan=False, separators=(",", ":")) + "\n"


def _unique_fields(pairs: list[tuple]) -> dict:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate progress field")
    return fields


def _progress_payload(line: str) -> str | None:
    message = _STAT_PREFIX.sub("", line, count=1)
    if message.startswith(_MARKER):
        return message[len(_MARKER):]
    if message and _MARKER.startswith(message):
        # A live read can end partway through the marker itself.
        return ""
    return None


def is_progress_line(line: str) -> bool:
    """Recognize the anchored transport, including an unfinished marker at EOF."""
    return _progress_payload(line) is not None


def decode_progress(line: str) -> ProgressEvent | None:
    """Decode one complete record, or return None for unrelated or invalid input."""
    payload = _progress_payload(line)
    if payload is None or not payload.endswith("\n"):
        return None
    payload = payload[:-1].removesuffix("\r")
    if "\n" in payload or "\r" in payload:
        return None
    try:
        fields = json.loads(payload, object_pairs_hook=_unique_fields)
        if not isinstance(fields, dict) or fields.keys() - {"eta_s"} != _REQUIRED:
            return None
        if "eta_s" in fields and fields["eta_s"] is None:
            return None
        event = ProgressEvent(**fields)
        _validate(event)
    except (ValueError, RecursionError):
        return None
    return event


def _write_progress(line: str, logger: Logger | None) -> None:
    if logger is not None:
        logger.info("%s", line[:-1])  # StreamHandler adds the newline and flushes.
        return
    with _STDOUT_LOCK:
        sys.stdout.write(line)
        sys.stdout.flush()


def emit_progress(
    stage: str, current: int, total: int, eta_s: int | float | None = None, *, logger: Logger | None = None,
) -> None:
    """Publish and flush progress. Failures in this telemetry leave work running."""
    try:
        if logger is None or logger.isEnabledFor(INFO):
            _write_progress(format_progress(stage, current, total, eta_s), logger)
    except Exception:
        # Preserve the command's original error handling and let interrupts propagate.
        pass
