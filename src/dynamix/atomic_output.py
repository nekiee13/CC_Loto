"""Publish complete output files without truncating the previous version."""

from contextlib import contextmanager
import os
from pathlib import Path
from stat import S_IMODE
import time
from typing import Iterator
from uuid import uuid4


def _replace(temporary: Path, destination: Path) -> None:
    deadline = time.monotonic() + 1.0
    while True:
        try:
            os.replace(temporary, destination)
            return
        except PermissionError:
            if os.name != "nt":
                raise
            # Ordinary Windows readers can temporarily prevent deletion of the old name.
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise
            time.sleep(min(0.05, remaining))


@contextmanager
def temporary_replacement(destination: Path) -> Iterator[Path]:
    """Replace the destination only after its sibling file has been written and closed."""
    temporary = destination.with_name(f".{destination.name}.{uuid4().hex}.tmp")
    temporary.touch(exist_ok=False)
    try:
        yield temporary
        if os.name == "posix":
            # Match the access mode of an existing output that a direct write would keep.
            try:
                mode = S_IMODE(destination.stat().st_mode)
            except FileNotFoundError:
                pass
            else:
                temporary.chmod(mode)
        _replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def write_atomic_text(destination: Path, text: str) -> None:
    with temporary_replacement(destination) as temporary:
        temporary.write_text(text, encoding="utf-8")
