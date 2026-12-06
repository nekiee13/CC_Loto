"""Bounded synthetic forecasts. Heavy imports are confined to family workers."""

from contextlib import ExitStack
import json
import logging
import math
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import time

if __name__ == "__main__" and not __package__:
    # A regular upstream package can outrank this project's namespace package on
    # sys.path. Keep its extra modules accessible while selecting our own adapters.
    import dynamix

    package_dir = str(Path(__file__).resolve().parent)
    dynamix.__path__ = [package_dir, *(path for path in dynamix.__path__ if path != package_dir)]

from dynamix.health import REMEDIES


MODELS = {
    "DynaMix": ("DynaMix",),
    "PCE": ("PCE",),
    "Darts": ("GRU", "LSTM", "TCN", "NBEATS", "Transformer", "TFT"),
}
FAMILY_SECONDS = 60.0
WORKER_REMEDY = "Check that the CLI and worker use the same project installation and retry the deep diagnostic."


def _reason(text):
    # Adapter and OS errors sometimes contain absolute paths, including on Windows.
    roots = (Path(__file__).resolve().parents[2], Path.home(), Path(tempfile.gettempdir()))
    for root in sorted(set(roots), key=lambda path: len(str(path)), reverse=True):
        for value in {str(root), root.as_posix()}:
            if value != root.anchor:
                text = re.sub(re.escape(value), "<local path>", text, flags=re.I if os.name == "nt" else 0)
    return " ".join(text.split())[:600]


def _failure(family, reason):
    remedy = REMEDIES[family]
    normalized = reason.casefold()
    if "failed building wheel for numpoly" in normalized or "gcc: not found" in normalized:
        remedy = "Use a compatible numpoly wheel or install the C toolchain described in docs/installation_guide.md."
    elif "no matching distribution" in normalized:
        remedy = "Check wheel availability for this Python version and platform in docs/installation_guide.md."
    return {"status": "failed", "reason": _reason(reason), "next_step": remedy}


class _AdapterErrors(logging.Handler):
    """Some production adapters log the exception and return None."""

    def __init__(self):
        super().__init__(logging.WARNING)
        self.reason = ""
        self.missing_weights = False

    def emit(self, record):
        self.reason = record.getMessage().partition("\n")[0]
        exc = record.exc_info[1] if record.exc_info else None
        seen = set()
        while exc is not None and id(exc) not in seen:
            seen.add(id(exc))
            if type(exc).__name__ == "LocalEntryNotFoundError":
                self.missing_weights = True
            exc = exc.__cause__ or exc.__context__


def _forecast(family, model, data):
    if family == "PCE":
        from dynamix.pce_narx import predict_pce_narx

        return predict_pce_narx(data, "TS_1", 1), ["PCE_Pred", "PCE_Lower", "PCE_Upper"], "PCE_Pred"
    if family == "DynaMix":
        from dynamix.dynamix_core import run_dynamix_forecast

        result = run_dynamix_forecast(data, "TS_1", 1)
        columns = ["TS_1"]
    else:
        from dynamix import constants, darts_core

        result = darts_core.run_darts_forecast(data, "TS_1", 1, model)
        columns = constants.TS_COLUMNS
    if result is None:
        return None, columns, "TS_1"
    if result.get("error"):
        raise ValueError(result["error"])
    if family == "Darts" and result.get("model_type") != model:
        raise ValueError("Adapter returned a different model type.")
    return result.get("forecast_df"), columns, "TS_1"


def _run_model(family, model, data):
    import pandas as pd

    errors = _AdapterErrors()
    logger = logging.getLogger("dynamix")
    logger.addHandler(errors)
    try:
        frame, columns, target = _forecast(family, model, data)
        if errors.missing_weights:
            return {"status": "missing", "reason": "Model configuration or weights missing from the local Hugging Face cache.",
                    "next_step": "Cache the configured DynaMix model files per docs/installation_guide.md."}
        if not isinstance(frame, pd.DataFrame):
            raise ValueError(errors.reason or "Adapter returned no forecast frame.")
        if len(frame) != 1 or list(frame.columns) != columns:
            raise ValueError("Forecast has the wrong horizon or columns.")
        # Darts deliberately pads its six non-target columns with NA.
        predicted = frame[[target]] if family == "Darts" else frame
        if not all(math.isfinite(float(value)) for value in predicted.iloc[0]):
            raise ValueError("Forecast contains a non-finite value.")
        return {"status": "available"}
    except Exception as exc:
        return _failure(family, f"{type(exc).__name__}: {exc}")
    finally:
        logger.removeHandler(errors)


def _worker(family, journal):
    def record(event):
        with journal.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event) + "\n")

    record({"source": str(Path(__file__).resolve())})
    if family == "device":
        try:
            import torch
            device = {"status": "verified", "device": "GPU (CUDA)" if torch.cuda.is_available() else "CPU"}
        except Exception as exc:
            device = {"status": "unverified", "reason": _reason(f"{type(exc).__name__}: {exc}")}
        record({"device": device})
        return

    import pandas as pd
    from dynamix import constants as config

    config.EXPORT_ENABLED = False
    config.DARTS_N_EPOCHS = 1
    config.DARTS_PL_TRAINER_KWARGS = {"logger": False, "enable_checkpointing": False, "enable_model_summary": False}
    data = pd.DataFrame({"TS_1": [float(1 + (i * 7 + i // 5) % 46) for i in range(72)]})
    for model in MODELS[family]:
        record({"started": model})
        record({"model": model, "result": _run_model(family, model, data)})


def _execute(args, work, env, deadline, cleanup_seconds):
    with ExitStack() as cleanup:
        job = None
        if os.name == "nt":
            from dynamix.health_windows import WorkerJob
            job = WorkerJob()
            cleanup.callback(job.close)
            # The supervisor waits until it belongs to our job before spawning any model code.
            gate = ("import subprocess,sys; "
                    "sys.exit(subprocess.call(sys.argv[1:], stdin=subprocess.DEVNULL) "
                    "if sys.stdin.buffer.read(1) == b'1' else 1)")
            args = [sys.executable, "-I", "-S", "-c", gate, *args]
        process = subprocess.Popen(args, cwd=work, env=env, stdin=subprocess.PIPE if job else subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   start_new_session=job is None)
        if job:
            try:
                job.attach(process)
                process.stdin.write(b"1")
            finally:
                process.stdin.close()
        try:
            code = process.wait(timeout=max(0, deadline - time.monotonic() - cleanup_seconds))
            return None if code == 0 else f"Worker exited with code {code}."
        except subprocess.TimeoutExpired:
            if job:
                job.stop(deadline)
            else:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            process.wait(timeout=max(.01, deadline - time.monotonic()))
            return "Family timeout (including startup and cleanup)."


def _invoke(family, seconds, command=None):
    deadline = time.monotonic() + seconds
    cleanup_seconds = min(3.0, seconds / 4)
    with tempfile.TemporaryDirectory(prefix="dynamix-health-") as work:
        journal = Path(work) / "events.jsonl"
        source = Path(__file__).resolve()
        args = command or [sys.executable, "-P", str(source), family]
        module_path = str(source.parents[1])
        if os.environ.get("PYTHONPATH"):
            module_path += os.pathsep + os.environ["PYTHONPATH"]
        env = dict(os.environ, HF_HUB_OFFLINE="1", HF_HUB_DISABLE_IMPLICIT_TOKEN="1",
                   PYTHONPATH=module_path,
                   DYNAMIX_OUTPUT_DIR=str(Path(work) / "output"), DYNAMIX_MODEL_CACHE_DIR=str(Path(work) / "cache"),
                   OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", PYTHONDONTWRITEBYTECODE="1")
        reason = _execute([*args, str(journal)], work, env, deadline, cleanup_seconds)
        events = []
        if journal.exists():
            for line in journal.read_text(encoding="utf-8").splitlines():
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError:
                    break  # Worker interrupted during its final write.
    if not events:
        return [], reason or "Worker did not report its source."
    if not isinstance(events[0], dict) or events[0].get("source") != str(source):
        return [], "Worker source does not match the running health diagnostic."
    return events[1:], reason


def probe_family(family, seconds=FAMILY_SECONDS, *, command=None):
    models = MODELS[family]
    try:
        events, interruption = _invoke(family, seconds, command)
    except (OSError, subprocess.SubprocessError) as exc:
        events, interruption = [], _reason(f"{type(exc).__name__}: {exc}")
    results = {e["model"]: e["result"] for e in events if "model" in e}
    started = {e["started"] for e in events if "started" in e}
    for name in models:
        if name in results:
            continue
        reason = interruption or "Worker returned no result."
        if name in started or name == models[0]:
            results[name] = {"status": "failed", "reason": reason, "next_step": WORKER_REMEDY}
        else:
            results[name] = {"status": "skipped", "reason": reason}
    statuses = {r["status"] for r in results.values()}
    status = statuses.pop() if len(statuses) == 1 else "failed"
    outcome = {"status": status, "models": results}
    if interruption:
        outcome.update(status="failed", reason=interruption, next_step=WORKER_REMEDY)
    elif status != "available":
        outcome.update(reason="See the individual model results.", next_step=REMEDIES[family])
    return outcome


def probe_runtime(report):
    families = {}
    for family, models in MODELS.items():
        discovery = report["optional"][family]
        if discovery["status"] == "installed":
            families[family] = probe_family(family)
        else:
            issue = {key: discovery[key] for key in ("status", "reason", "next_step")}
            families[family] = {**issue, "models": {name: issue.copy() for name in models}}
    if report["device"]["status"] == "unverified":
        try:
            events, error = _invoke("device", 15)
            report["device"] = next((e["device"] for e in events if "device" in e),
                                    {"status": "unverified", "reason": error or "No device result."})
        except (OSError, subprocess.SubprocessError) as exc:
            report["device"] = {"status": "unverified", "reason": type(exc).__name__}
    return families


if __name__ == "__main__":
    _worker(sys.argv[1], Path(sys.argv[2]))
