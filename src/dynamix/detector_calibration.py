"""Reproduce the U14 single-ball experiment in a fresh directory."""
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
import platform
from datetime import datetime, timezone
from importlib.metadata import version
from statistics import NormalDist

import opt
from opt.opt_config import OptConfig
from opt.opt_data import compute_grid_fingerprint, load_statgrid_run
from opt.opt_uncertainty import classify_edge
from dynamix import detector_status


_RUN_STAGE = """\
import importlib.util
from pathlib import Path
import runpy
import sys

module, source_root, opt_root = sys.argv[1:4]
for name, path in ((module, Path(source_root, *module.split('.')).with_suffix('.py')),
                   ('opt.opt_config', Path(opt_root, 'opt', 'opt_config.py'))):
    origin = importlib.util.find_spec(name).origin
    if not origin or Path(origin).resolve() != path.resolve():
        raise RuntimeError(f'Calibration source mismatch for {name}: {origin}')
sys.argv = [module, *sys.argv[4:]]
runpy.run_module(module, run_name='__main__', alter_sys=True)
"""


STRATEGIES = ("greedy",)
HISTORY_LENGTHS = (200, 613)
WEIGHTS = (1, 1.3, 10)
REPLICATES = 5


def wilson(detections, valid):
    """Two-sided 95% Wilson score interval for independent valid histories."""
    if not valid:
        return None
    z = NormalDist().inv_cdf(.975)
    proportion = detections / valid
    center = proportion + z*z/(2*valid)
    radius = z * math.sqrt(proportion*(1-proportion)/valid + z*z/(4*valid*valid))
    denominator = 1 + z*z/valid
    return [max(0., (center-radius)/denominator), min(1., (center+radius)/denominator)]


def summarize_cell(records):
    outcomes = [r["detected"] for r in records if type(r.get("detected")) is bool and "error" not in r]
    detections = sum(outcomes)
    valid = len(outcomes)
    return dict(detections=detections, valid=valid, failed=len(records)-valid,
                interval=wilson(detections, valid),
                meets_target=len(records) == valid == REPLICATES and detections/REPLICATES >= .8)


class InvalidExperiment(ValueError):
    """The evidence cannot support either a detection or a miss."""


def require(condition, detail):
    if not condition:
        raise InvalidExperiment(detail)


def economic_detection(summary, observations, eval_ids):
    board = summary["scoreboard"]
    require(set(board) == {*STRATEGIES, "naive_greedy"}, "unexpected scoreboard population")
    require(board["naive_greedy"].get("role") == "descriptive_control"
            and not board["naive_greedy"].get("verdict"), "invalid descriptive control")
    labels = []
    for strategy in STRATEGIES:
        row = board[strategy]
        rows = [r for r in observations if r["optimizer"] == strategy]
        require([int(r["dataset_index"]) for r in rows] == eval_ids, "incomplete EVAL diagnostics")
        require(all(int(r["tickets_count"]) == 1 and math.isfinite(float(r["profit"]))
                    and 0 <= float(r["q_any"]) <= 1 for r in rows), "invalid portfolio")
        require(row["sample_status"] == "valid" and row["exposure"] == "matched"
                and row["actual_tickets"] == row["evaluated_draws"] == len(eval_ids)
                and row["control_tickets_per_draw"] == 1, "invalid matched exposure")
        require(summary["results"][strategy]["rows"] == len(eval_ids)
                and summary["slice"]["eval_steps_dataset_index"] == eval_ids,
                "incomplete strategy result")
        require(all(math.isfinite(row[key]) for key in ("edge_eur_ci_low", "edge_eur_ci_high",
                                                        "net_eur", "baseline_net_eur")),
                "invalid economic interval")
        require(row["verdict"] in {"NO_EDGE", "UNCERTAIN", "WEAK_EDGE", "ROBUST_EDGE"}
                and row["verdict_reason"], "missing verdict evidence")
        expected = classify_edge(row["edge_eur_ci_low"], row["edge_eur_ci_high"],
                                 draws=len(eval_ids), exposure="matched", sample_status="valid",
                                 ece=row["qany_ece"] if row["calibration_available"] else None)
        require(expected == (row["verdict"], row["verdict_reason"]), "inconsistent U1 verdict")
        labels.append(row["verdict"])
    return any(label in {"WEAK_EDGE", "ROBUST_EDGE"} for label in labels)


def run_history(directory, draws, seed, weight):
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=False)
    history = directory / "synthetic-history.csv"
    output = directory / "Output"
    env = dict(os.environ, DYNAMIX_MODELS="naive", DYNAMIX_NAIVE_SEED="42",
               DYNAMIX_DATA_FILE=str(history), DYNAMIX_OUTPUT_DIR=str(output),
               DYNAMIX_MODEL_CACHE_DIR=str(directory / "cache"))
    roots = (str(Path(__file__).resolve().parents[1]),
             str(Path(opt.__file__).resolve().parents[1]))
    env["PYTHONPATH"] = os.pathsep.join(filter(None, (*roots, env.get("PYTHONPATH"))))
    elapsed = {}

    def stage(name, module, *args):
        start = time.monotonic()
        log = directory / (name + ".log")
        with log.open("wb") as stream:
            process = subprocess.run([sys.executable, "-c", _RUN_STAGE, module, *roots, *map(str, args)],
                                     cwd=directory, env=env, stdout=stream,
                                     stderr=subprocess.STDOUT, timeout=120)
        elapsed[name] = time.monotonic() - start
        if process.returncode:
            raise RuntimeError(f"{name} exited {process.returncode}. See {log}")
        return log

    warmup = draws - 44
    train_end = draws - 25
    eval_ids = list(range(train_end + 1, draws))
    stage("generate", "dynamix.demo", "--output", history, "--draws", draws,
          "--seed", seed, "--ball", 1, "--weight", weight)
    with history.open() as stream:
        records = list(csv.DictReader(stream))
    inclusions = sum(int(r["TS_1"]) == 1 for r in records)
    require(len(records) == draws and (weight != 10 or inclusions == draws), "invalid planted input")
    forecast = stage("forecast", "dynamix.entrypoints.run_cli", "--horizon", 1)
    predictions = {}
    for line in forecast.read_text(errors="replace").splitlines():
        if line.startswith("| naive-"):
            model, step, *values = (s.strip() for s in line.strip("|").split("|"))
            require(step == "t+1" and len(values) == 7, "invalid forecast matrix")
            predictions[model] = list(map(int, values))
    require(set(predictions) == {"naive-last", "naive-freq"}
            and predictions["naive-last"] == [int(records[-1][f"TS_{i}"]) for i in range(1, 8)],
            "missing Stage 1 predictions")
    stage("export", "dynamix.stat", "--warmup", warmup, "--workers", 1)
    exports = list((output / "Reports/Exports/StatGrid").glob("*/schema.json"))
    require(len(exports) == 1, "Stage 2 must produce one fresh StatGrid export")
    grid_dir = exports[0].parent
    cfg = OptConfig()
    grid = load_statgrid_run(cfg, str(grid_dir))
    require(set(grid.model) == set(predictions) and set(grid.run_id) == {grid_dir.name}
            and grid.groupby("dataset_index").size().to_dict() == dict.fromkeys(range(warmup, draws), 98),
            "incomplete Stage 2 grid")
    keys = ["dataset_index", "model", "ts", "rounding_id"]
    require(not grid.duplicated(keys).any() and set(grid.ts) == set(cfg.ts_list)
            and grid.groupby(["dataset_index", "model", "ts"]).size().eq(7).all(),
            "incomplete Stage 2 positions")
    for r in grid[grid.model == "naive-last"].itertuples():
        require(r.pred == int(records[r.dataset_index - 1][r.ts])
                and r.true == int(records[r.dataset_index][r.ts]), "incorrect historical origin")
    stage("optimize", "dynamix.entrypoints.orchestrator", "--run-id", grid_dir.name,
          "--optimizer", "greedy", "--slice-mode", "index", "--train-end-step", train_end,
          "--eval-start-step", train_end + 1, "--eval-end-step", draws - 1, "--max-tickets", 1,
          "--shortlist-m", 2, "--beam", 8, "--baseline-seeds", 3, "--seed", 123, "--resume", "none")
    report = output / "Reports/Optimization"
    summary = json.loads((report / "summary_current.json").read_text(encoding="utf-8"))
    require(summary["grid_run_id"] == grid_dir.name
            and summary["grid_fingerprint"] == compute_grid_fingerprint(grid, cfg.ts_list)
            and summary["slice"]["train_steps_dataset_index"] == list(range(warmup, train_end + 1)),
            "Stage 3 provenance mismatch")
    with (report / "Diagnostics/diagnostics_current.csv").open() as stream:
        detected = economic_detection(summary, list(csv.DictReader(stream)), eval_ids)
    return dict(seed=seed, weight=weight, history_length=draws, inclusions=inclusions,
                history_sha256=hashlib.sha256(history.read_bytes()).hexdigest(),
                detected=detected, elapsed_seconds=elapsed, grid_run_id=grid_dir.name,
                grid_fingerprint=summary["grid_fingerprint"], greedy=summary["scoreboard"]["greedy"])


def sweep(directory):
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=False)
    cells = []
    started = time.monotonic()
    for ni, n in enumerate(HISTORY_LENGTHS):
        for wi, weight in enumerate(WEIGHTS):
            records = []
            for k in range(REPLICATES):
                seed = 140000 + 1000*ni + 100*wi + k
                try:
                    result = run_history(directory / str(seed), n, seed, weight)
                except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError) as exc:
                    result = dict(seed=seed, error=f"{type(exc).__name__}: {exc}")
                records.append(result)
                print(f"n={n} weight={weight} seed={seed} detected={result.get('detected')}", flush=True)
            cells.append(dict(n=n, weight=weight, records=records, **summarize_cell(records)))
    evidence = dict(cells=cells, elapsed_seconds=time.monotonic()-started)
    (directory / "power.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    return evidence


def run_pair(directory):
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=False)
    sources = detector_status.source_manifest()
    report = (detector_status.EVIDENCE / "detector_power.md").read_bytes().replace(b"\r\n", b"\n")
    arms = {name: run_history(directory / name, 200, 14001, weight)
            for name, weight in (("fair", 1), ("plant", 10))}
    require(sources == detector_status.source_manifest(), "source changed during calibration")
    record = dict(suite=detector_status.VERSION, tested_profile=detector_status.PROFILE,
                  sources=sources, completed_at_utc=datetime.now(timezone.utc).isoformat(),
                  environment=dict(platform=platform.platform(), python=platform.python_version(),
                                   packages={p: version(p) for p in ("numpy", "pandas", "scipy", "scikit-learn")}),
                  power_sha256=hashlib.sha256(report).hexdigest(), **arms)
    (directory / "pair.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--sweep", action="store_true", help="run the complete 30-history protocol")
    modes.add_argument("--pair", action="store_true", help="run the frozen confirmation pair and write pair.json")
    parser.add_argument("--draws", type=int)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--weight", type=float)
    args = parser.parse_args()
    if args.sweep or args.pair:
        if any(value is not None for value in (args.draws, args.seed, args.weight)):
            parser.error("pair and sweep define their own history lengths, seeds and weights")
        if args.pair:
            run_pair(args.directory)
            return
        evidence = sweep(args.directory)
        if any(cell["failed"] for cell in evidence["cells"]):
            raise SystemExit("Incomplete histories recorded in power.json")
        return
    if None in (args.draws, args.seed, args.weight):
        parser.error("provide --draws, --seed and --weight for one history")
    print(json.dumps(run_history(args.directory, args.draws, args.seed, args.weight), indent=2))


if __name__ == "__main__":
    main()
