"""Conditional whole-draw randomization for the Stage 3 optimizer."""
from __future__ import annotations

from dataclasses import asdict, replace
import hashlib
import json
import logging
import math
from pathlib import Path
import random
import time
from uuid import uuid4

import pandas as pd

from dynamix.detector_status import source_manifest
from .opt_config import COMPARATOR_VERSION
from .opt_data import compute_grid_fingerprint
from .opt_diagnostics import ensure_dirs


VERSION = "within-partition-fisher-yates-v1"


def _digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, allow_nan=False).encode()).hexdigest()


def expanded_grid_digest(grid):
    digest = hashlib.sha256(json.dumps(list(grid.columns)).encode())
    digest.update(pd.util.hash_pandas_object(grid, index=False).to_numpy(dtype="<u8").tobytes())
    return digest.hexdigest()


def experiment(cfg, run_id, grid, membership):
    settings = {k: v for k, v in asdict(cfg).items() if not isinstance(v, Path) and
                k not in {"control", "control_seed", "control_replicates", "resume", "opt_run_id",
                          "grid_run_id", "quiet", "progress_every", "progress_show_eta"}}
    description = dict(comparator_version=COMPARATOR_VERSION, grid_run_id=run_id, expanded_grid_sha256=expanded_grid_digest(grid),
                       grid_metadata=dict(grid.attrs), membership=membership, settings=settings,
                       installed_sources_sha256=_digest(source_manifest()), algorithm=VERSION)
    return dict(description, identity=_digest(description))


def truth_vectors(grid, positions):
    if len(positions) != 7 or len(set(positions)) != 7:
        raise ValueError("Permutation control requires seven distinct positions")
    cells = grid.groupby(["dataset_index", "ts"]).true
    counts = cells.nunique().unstack()
    if set(counts.columns) != set(positions) or not counts.eq(1).all().all():
        raise ValueError("Every event requires one consistent truth for each position")
    return cells.first()


def permutation_mapping(membership, master_seed, replicate):
    seed = int(_digest([VERSION, master_seed, replicate]), 16)
    rng = random.Random(seed)
    mapping = {}
    for role in ("train", "eval"):
        ids = sorted(membership[f"{role}_steps_dataset_index"])
        sources = ids.copy()
        rng.shuffle(sources)
        mapping.update(zip(ids, sources))
    return seed, mapping


def reassign(grid, vectors, mapping):
    shuffled = grid.copy()
    mask = shuffled.dataset_index.isin(mapping)
    rows = shuffled.loc[mask]
    source_cells = pd.MultiIndex.from_arrays([rows.dataset_index.map(mapping), rows.ts])
    values = vectors.loc[source_cells].to_numpy()
    shuffled.loc[mask, "true"] = values
    shuffled.loc[mask, "hit"] = (rows.rounded.to_numpy() == values).astype(int)
    shuffled.loc[mask, "abs_err"] = abs(rows.pred.to_numpy() - values)
    return shuffled


def measurement(summary, strategy, eval_ids, budget):
    row = summary["scoreboard"].get(strategy, {})
    reason = None
    edge = row.get("edge_eur")
    if not row:
        reason = "strategy row absent"
    elif strategy == "milp" and "fell back" in summary["results"].get(strategy, {}).get("note", ""):
        reason = "MILP backend unavailable"
    elif row.get("sample_status") != "valid":
        reason = "invalid draw observations"
    elif (row.get("exposure") != "matched" or row.get("evaluated_draws") != len(eval_ids)
          or row.get("actual_tickets") != budget * len(eval_ids)):
        reason = "incomplete draws or unequal exposure"
    elif type(edge) not in (float, int) or not math.isfinite(edge):
        reason = "nonfinite or missing edge"
    return dict(status="unavailable" if reason else "valid", reason=reason,
                edge_eur=None if reason else edge)


def summarize(observed, shuffled):
    edges = [r["edge_eur"] for r in shuffled if r["status"] == "valid"]
    edge = observed["edge_eur"]
    tail = sum(x >= edge for x in edges) if edge is not None else None
    ties = edges.count(edge) if edge is not None else None
    complete = observed["status"] == "valid" and len(edges) == len(shuffled)
    return dict(observed=observed, observed_edge_eur=edge, shuffled=shuffled, planned=len(shuffled),
                valid=len(edges), failed=sum(r["status"] == "failed" for r in shuffled),
                unavailable=sum(r["status"] == "unavailable" for r in shuffled),
                tail_count=tail, tie_count=ties, status="complete" if complete else "incomplete",
                permutation_p=(1 + tail) / (1 + len(shuffled)) if complete else None)


def run_permutation(cfg, run_id, grid, membership, optimize_slice):
    started = time.monotonic()
    train = membership["train_steps_dataset_index"]
    evaluation = membership["eval_steps_dataset_index"]
    if not train or not evaluation or max(train) >= min(evaluation):
        raise ValueError("Permutation requires nonempty TRAIN strictly before EVAL")
    provenance = experiment(cfg, run_id, grid, membership)
    vectors = truth_vectors(grid, cfg.ts_list)
    invocation = uuid4().hex
    root = cfg.opt_dir / "Permutation" / invocation
    root.mkdir(parents=True, exist_ok=False)
    strategies = sorted("evolutionary" if s == "evo" else s for s in cfg.which_optimizers())
    k = cfg.control_replicates or 9
    observations = {s: [] for s in strategies}
    assignments = []
    for number in range(k + 1):
        arm = grid
        if number:
            seed, mapping = permutation_mapping(membership, cfg.control_seed, number)
            arm = reassign(grid, vectors, mapping)
            assignments.append(dict(replicate=number, seed_hex=hex(seed), source_by_destination=mapping))
        path = root / ("observed" if number == 0 else f"shuffle_{number}")
        diag = path / "Diagnostics"
        local = replace(cfg, opt_dir=path, state_dir=path / "State", diag_dir=diag,
                        diag_history_dir=diag / "history", graphs_dir=path / "Graphs")
        ensure_dirs(local)
        fp = compute_grid_fingerprint(arm, cfg.ts_list)
        fp["permutation_arm"] = _digest([provenance["identity"], cfg.control_seed, k, number])
        try:
            optimize_slice(local, run_id, arm, membership, time.monotonic(), grid_fp=fp)
            summary = json.loads((path / "summary_current.json").read_text(encoding="utf-8"))
            measured = {s: measurement(summary, s, membership["eval_steps_dataset_index"],
                                       cfg.max_tickets_per_draw) for s in strategies}
        except Exception as exc:
            # Keep each attempted arm and its diagnostic. Never substitute another seed.
            (path / "failure.txt").write_text(f"{type(exc).__name__}: {exc}", encoding="utf-8")
            measured = {s: dict(status="failed", edge_eur=None, reason=type(exc).__name__) for s in strategies}
        for s, observation in measured.items():
            observations[s].append(observation)
    scientific = dict(experiment=provenance, master_seed=cfg.control_seed, replicates=k,
                      unit="complete draw within TRAIN and EVAL separately", assignments=assignments,
                      sampling="with replacement, identities and ties included",
                      seed_schedule="SHA-256 of JSON [algorithm, master_seed, one-based replicate]; "
                                    "Python Random.shuffle on ascending TRAIN then EVAL event IDs",
                      optimizer_seed=cfg.seed, random_ticket_seed=cfg.seed, bootstrap_seed=cfg.seed,
                      conditional_fit="lbfgs logistic regression; three-fold isotonic calibration",
                      scoreboard={s: summarize(rows[0], rows[1:]) for s, rows in observations.items()})
    path = cfg.opt_dir / f"control_{invocation}.json"
    report = dict(control="permutation", scientific=scientific, invocation=invocation,
                  elapsed_seconds=time.monotonic() - started)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    tmp.replace(path)
    log = logging.getLogger("dynamix.opt")
    for strategy, row in scientific["scoreboard"].items():
        log.info("[OPT] %s: observed edge %s EUR; %d/%d valid within-partition whole-draw "
                 "shuffles; %s tied or exceeded; permutation_p=%s",
                 strategy, row["observed_edge_eur"], row["valid"], k, row["tail_count"],
                 row["permutation_p"] if row["permutation_p"] is not None else "unavailable")
    return path
