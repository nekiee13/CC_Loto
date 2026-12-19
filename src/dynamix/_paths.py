"""Shared path resolution for application entry points and data readers."""

from pathlib import Path


def _repo_root(
    module_file: str, *, levels: int = 2, fallback_to_cwd: bool = True
) -> Path:
    """Resolve the caller's repository root using its existing failure policy."""
    try:
        return Path(module_file).resolve().parents[levels]
    except Exception:
        if not fallback_to_cwd:
            raise
        return Path.cwd()
