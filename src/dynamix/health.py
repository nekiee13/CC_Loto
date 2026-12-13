"""Collect runtime diagnostics without importing model adapters or loading weights."""

from __future__ import annotations

import json
import os
import platform
import sys
import tempfile
from contextlib import ExitStack
from importlib import metadata, util
from pathlib import Path

from dynamix import constants as C
from dynamix.naive_core import ANALYTIC_MODELS, NAIVE_MODELS


CORE = ("numpy", "pandas", "scipy", "scikit-learn", "plotly")
FAMILIES = {
    "DynaMix": ("torch", "huggingface-hub", "safetensors", "statsmodels"),
    "PCE": ("chaospy", "numpoly"),
    "Darts": ("torch", "darts", "pytorch-lightning"),
    "MILP": ("pulp",),
    "Streamlit": ("streamlit",),
}
MODEL_FAMILIES = ("DynaMix", "PCE", "Darts")
REMEDIES = {
    "DynaMix": "Install the models extra and configure the upstream DynaMix source and model files.",
    "PCE": "Install chaospy and numpoly using compatible wheels or the source-build instructions in docs/installation_guide.md.",
    "Darts": "Install darts[torch] with the PyTorch build for your platform per docs/installation_guide.md.",
    "MILP": "Install the milp extra to enable PuLP.",
    "Streamlit": "Install the gui extra to enable Streamlit.",
}


def _dependency(distribution: str) -> dict:
    module = {"scikit-learn": "sklearn"}.get(distribution, distribution.replace("-", "_"))
    try:
        version = metadata.version(distribution)
    except metadata.PackageNotFoundError:
        version = None
    except (OSError, ValueError):
        return {"status": "failed", "reason": "Unreadable installation metadata."}
    try:
        found = util.find_spec(module) is not None
    except (ImportError, ValueError, OSError):
        return {"status": "failed", "reason": "Module discovery failed.", "version": version}
    if not found or version is None:
        return {"status": "missing", "version": version}
    return {"status": "installed", "version": version}


def _has_upstream_source() -> bool:
    import dynamix

    roots = [Path(p) for p in dynamix.__path__]
    roots.extend(base / "src" / "dynamix" for base in (C.DYNAMIX_REPO_DIR, C.REPO_ROOT / "DynaMix-python"))
    return any(
        (root / "model/forecaster.py").is_file() and (root / "utilities/utilities.py").is_file()
        for root in roots
    )


def _family(name: str, installed: dict) -> dict:
    deps = {dep: installed[dep] for dep in FAMILIES[name]}
    if name == "DynaMix":
        deps["upstream_source"] = {"status": "installed" if _has_upstream_source() else "missing"}
    incomplete = [dep for dep, entry in deps.items() if entry["status"] != "installed"]
    if not incomplete:
        return {"status": "installed", "dependencies": deps}
    remedy = REMEDIES[name]
    if name in MODEL_FAMILIES and sys.version_info[:2] == (3, 14):
        remedy += " On Python 3.14, check cp314 wheel availability or use the verified Python 3.13 environment."
    return {
        "status": "failed" if any(deps[d]["status"] == "failed" for d in incomplete) else "missing",
        "dependencies": deps,
        "reason": "Check " + ", ".join(incomplete) + ".",
        "next_step": remedy,
    }


def _data() -> dict:
    # Import the required CSV stack here so missing/broken binaries can be diagnosed.
    try:
        from dynamix import data_utils
    except Exception as exc:
        return {"status": "unverified", "reason": f"CSV reader unavailable ({type(exc).__name__}).",
                "next_step": "Repair the core installation and retry."}
    try:
        path = data_utils._resolve_data_path(None)
        raw = data_utils.read_draw_csv(path)
    except FileNotFoundError:
        return {"status": "missing", "present": False, "next_step": "Set DYNAMIX_DATA_FILE to a readable draw CSV."}
    except (OSError, ValueError):
        return {"status": "invalid", "reason": "Cannot read the configured CSV.",
                "next_step": "Check the file permissions, CSV format and encoding."}
    result = {"present": True, "shape": list(raw.shape)}
    try:
        validated = data_utils.validate_draw_frame(raw, logger=None)
    except (ValueError, TypeError, OverflowError):
        # Production exceptions can include the original value.
        return {**result, "status": "invalid", "domain_valid": False,
                "next_step": "Check the Date and seven TS columns against the published date and positional integer rules."}
    minimum = C.MIN_HISTORY_LENGTH
    if len(validated) < minimum:
        return {**result, "status": "insufficient_history", "domain_valid": True,
                "next_step": f"Provide at least {minimum} observations for the default forecast."}
    return {**result, "status": "valid", "domain_valid": True}


def _output() -> dict:
    path = Path(os.environ.get("DYNAMIX_OUTPUT_DIR", "").strip() or C.OUTPUT_DIR)
    try:
        # Test real creation (including nested names and ACLs). Remove only probe-owned
        # empty directories. Never remove an existing directory or its contents.
        missing = []
        directory = path.absolute()
        while not directory.exists() and directory != directory.parent:
            missing.append(directory)
            directory = directory.parent
        with ExitStack() as cleanup:
            for directory in reversed(missing):
                try:
                    directory.mkdir()
                except FileExistsError:
                    if not directory.is_dir():
                        raise
                else:
                    cleanup.callback(directory.rmdir)
            with tempfile.TemporaryFile(dir=path) as probe:
                probe.write(b"health")
                probe.flush()
        return {"status": "writable", "creatable": bool(missing)}
    except (OSError, ValueError):
        return {"status": "unwritable", "next_step": "Set DYNAMIX_OUTPUT_DIR to a writable directory."}


def _collect_installation() -> dict:
    """Return one JSON-compatible snapshot. Dependency discovery never runs a model."""
    names = set(CORE).union(*FAMILIES.values())
    installed = {name: _dependency(name) for name in names}
    core = {name: installed[name] for name in CORE}
    optional = {name: _family(name, installed) for name in FAMILIES}
    try:
        package = {"status": "installed", "version": metadata.version("dynamix-lottery")}
    except (metadata.PackageNotFoundError, OSError, ValueError):
        package = {"status": "missing", "next_step": "Run python -m pip install -e . in the checkout."}
    torch_found = installed["torch"]["status"] == "installed"
    environment = "venv" if sys.prefix != sys.base_prefix else "system"
    if (Path(sys.prefix) / "conda-meta").is_dir():
        environment = "conda"
    return {
        "mode": "shallow",
        "python": {"version": platform.python_version(), "implementation": platform.python_implementation(),
                   "platform": sys.platform, "environment": environment},
        "package": package,
        "core": core,
        "built_in_models": list(NAIVE_MODELS + ANALYTIC_MODELS),
        "optional": optional,
        "device": {"status": "unverified" if torch_found else "unavailable",
                   "reason": "CUDA has not been probed." if torch_found else "CUDA requires a working PyTorch installation."},
        "data": _data(),
        "output": _output(),
    }


def _summarize(report: dict) -> tuple[str, str]:
    """Summarize input readiness separately from the evidence that a model can run."""
    core_ready = all(dep["status"] == "installed" for dep in report["core"].values())
    if not core_ready or report["data"]["status"] != "valid" or report["output"]["status"] != "writable":
        return "fatal", "unavailable"

    degraded = report["package"]["status"] != "installed" or any(
        item["status"] != "installed" for item in report["optional"].values()
    )
    if report["mode"] == "deep":
        models = [model for family in report["probes"].values() for model in family["models"].values()]
        passed = sum(model["status"] == "available" for model in models)
        degraded = degraded or any(family["status"] != "available" for family in report["probes"].values())
        capability = "available" if passed else "unavailable"
    else:
        candidate_found = any(report["optional"][name]["status"] == "installed" for name in MODEL_FAMILIES)
        capability = "unverified" if candidate_found else "unavailable"

    return ("degraded" if degraded else "healthy"), capability


def build_health_report(*, deep: bool = False) -> dict:
    """Collect health evidence, optionally running bounded synthetic forecasts."""
    report = _collect_installation()
    if deep:
        from dynamix.health_probe import probe_runtime
        report["mode"] = "deep"
        report["probes"] = probe_runtime(report)
    report["status"], report["forecast_capability"] = _summarize(report)
    return report


def serialize_health_report(report: dict) -> bytes:
    """Canonical CLI and Streamlit download format, including its final newline."""
    return (json.dumps(report, indent=2, allow_nan=False, sort_keys=True) + "\n").encode("utf-8")
