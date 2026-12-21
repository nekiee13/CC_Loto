"""Overlay witness construction and statistical reports."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from .backtest import HitDistribution, MultiHitCounts, OverlayDistribution, OverlayWitness, Stats
from .candidate_grid import ROUNDING_MODE_LABELS, RoundingMode, apply_round, rounding_mode_id
from .lottery_rules import validate_truth_value

# Mutable configuration and legacy patch points live in the public stat facade.


def init_overlay_distribution() -> OverlayDistribution:
    from . import stat as runtime

    return {h: 0 for h in range(len(runtime.TS_LIST) + 1)}


def _model_rank(model_name: str) -> int:
    from . import stat as runtime

    try:
        return runtime.MODEL_NAMES.index(model_name)
    except ValueError:
        return 10_000


def _finalize_candidates(
    candidates: List[Dict[str, Any]],
    max_keep: int,
) -> List[Dict[str, Any]]:
    candidates.sort(
        key=lambda c: (
            float(c.get("abs_err", 1e18)),
            _model_rank(str(c.get("model", ""))),
            int(c.get("rounding", 999)),
        )
    )
    if max_keep and max_keep > 0:
        return candidates[:max_keep]
    return candidates


def build_overlay_witness_for_step(
    true_row: pd.Series,
    model_forecasts: Dict[str, Dict[str, float]],
) -> Tuple[int, Dict[str, Any]]:
    from . import stat as runtime

    per_ts_candidates: Dict[str, List[Dict[str, Any]]] = {ts: [] for ts in runtime.TS_LIST}

    for model_name, forecast_map in model_forecasts.items():
        if model_name not in runtime.MODEL_NAMES or not forecast_map:
            continue

        for ts_name in runtime.TS_LIST:
            if ts_name not in forecast_map:
                continue
            if ts_name not in true_row.index:
                raise ValueError(f"Invalid truth: missing column '{ts_name}'")
            true_val = validate_truth_value(true_row[ts_name], ts_name)
            try:
                pred_val = float(forecast_map[ts_name])
            except Exception:  # noqa: BLE001
                continue
            if not math.isfinite(pred_val):
                runtime.log.warning("Skipping non-finite overlay prediction ts=%s model=%s", ts_name, model_name)
                continue

            for mode in RoundingMode:
                rounded = apply_round(pred_val, mode)
                if rounded == true_val:
                    abs_err = float(abs(pred_val - float(true_val)))
                    per_ts_candidates[ts_name].append(
                        {
                            "model": model_name,
                            "rounding": rounding_mode_id(mode),
                            "pred": float(pred_val),
                            "rounded": int(rounded),
                            "true": int(true_val),
                            "abs_err": abs_err,
                        }
                    )

    overlay_hits = sum(1 for ts in runtime.TS_LIST if per_ts_candidates.get(ts))

    witness_per_ts: Dict[str, Any] = {}
    for ts_name in runtime.TS_LIST:
        cand = per_ts_candidates.get(ts_name, [])
        if cand:
            cand_sorted = _finalize_candidates(
                cand,
                max_keep=(runtime.STATS_OVERLAY_MAX_CANDIDATES_PER_TS if runtime.STATS_OVERLAY_STORE_ALL_HITS else 1),
            )
            best = cand_sorted[0] if cand_sorted else None
            witness_per_ts[ts_name] = {
                "best": best,
                "all_hits": cand_sorted if runtime.STATS_OVERLAY_STORE_ALL_HITS else ([best] if best else []),
            }
        else:
            witness_per_ts[ts_name] = {"best": None, "all_hits": []}

    return overlay_hits, witness_per_ts


def print_results(
    stats: Stats,
    hit_dist: HitDistribution,
    multi_hit: MultiHitCounts,
    overlay_dist: OverlayDistribution,
    duration: float,
) -> None:
    from . import stat as runtime

    print("\n" + "=" * 80)
    print(f"STATISTICS REPORT (Total Time: {duration:.2f} s)\n")

    for mode in RoundingMode:
        label = ROUNDING_MODE_LABELS[mode]
        print(f"--- Per-TS statistics: {label} ---")
        headers = ["Model"] + runtime.TS_LIST
        rows2: List[List[Any]] = []
        for m in runtime.MODEL_NAMES:
            row = [m] + [stats[mode][m].get(ts, 0) for ts in runtime.TS_LIST]
            rows2.append(row)
        runtime.DU.print_markdown_table(headers, rows2)
        print()

    for mode in RoundingMode:
        label = ROUNDING_MODE_LABELS[mode]
        print(f"--- Hit distribution: {label} ---")
        headers = ["Model", "3 hits", "4 hits", "5 hits", "6 hits", "7 hits"]
        rows3 = []
        for m in runtime.MODEL_NAMES:
            d = hit_dist[mode][m]
            rows3.append([m, d.get(3, 0), d.get(4, 0), d.get(5, 0), d.get(6, 0), d.get(7, 0)])
        runtime.DU.print_markdown_table(headers, rows3)
        print()

    print("=" * 80)
    print("OVERLAY SUMMARY (Best Combination)")
    print(
        "Counts of steps where the union of ALL models and ALL rounding options "
        "produced X unique correct hits.\n"
    )

    headers = ["Type", "3 hits", "4 hits", "5 hits", "6 hits", "7 hits"]
    row = [
        "All models & roundings",
        overlay_dist.get(3, 0),
        overlay_dist.get(4, 0),
        overlay_dist.get(5, 0),
        overlay_dist.get(6, 0),
        overlay_dist.get(7, 0),
    ]
    runtime.DU.print_markdown_table(headers, [row])
    print("\n" + "=" * 80)


def _print_rounding_legend() -> None:
    print("Rounding legend:")
    for mode in RoundingMode:
        print(ROUNDING_MODE_LABELS[mode])
    print("")


def print_overlay_witness_report(
    overlay_witnesses: List[OverlayWitness],
    *,
    max_per_hit: Optional[int] = None,
    show_multihit: bool = False,
    max_multihit_candidates_per_ts: int = 20,
) -> None:
    from . import stat as runtime

    if not overlay_witnesses:
        print("----\n(No overlay witness records stored in this checkpoint.)\n")
        return

    print("----\n")
    _print_rounding_legend()

    by_hits: Dict[int, List[OverlayWitness]] = {h: [] for h in range(0, len(runtime.TS_LIST) + 1)}
    for w in overlay_witnesses:
        try:
            h = int(w.get("overlay_hits", 0))
        except Exception:
            h = 0
        by_hits.setdefault(h, []).append(w)

    for h in (7, 6, 5, 4, 3):
        group = by_hits.get(h, [])
        if not group:
            continue

        print(f"**{h} hits**\n")
        count_printed = 0

        for idx_in_group, w in enumerate(group, start=1):
            if max_per_hit is not None and count_printed >= max_per_hit:
                break

            dataset_index = w.get("dataset_index", "N/A")
            step_label = w.get("step_label", None)
            if not step_label:
                date_str = w.get("date", "N/A")
                step_label = f"Date={date_str}"

            print(f"#{idx_in_group}  (dataset index={dataset_index}, {step_label})")

            per_ts = w.get("per_ts", {}) or {}

            model_row: List[str] = []
            rounding_row: List[str] = []

            for ts in runtime.TS_LIST:
                ts_rec = per_ts.get(ts, {}) if isinstance(per_ts, dict) else {}
                best = ts_rec.get("best") if isinstance(ts_rec, dict) else None
                if isinstance(best, dict) and best:
                    model_row.append(str(best.get("model", "-")))
                    rounding_row.append(str(best.get("rounding", "-")))
                else:
                    model_row.append("-")
                    rounding_row.append("-")

            headers = ["Serie"] + runtime.TS_LIST
            rowsx = [
                ["Model"] + model_row,
                ["Rounding"] + rounding_row,
            ]
            runtime.DU.print_markdown_table(headers, rowsx)

            if show_multihit:
                multi_lines: List[str] = []
                for ts in runtime.TS_LIST:
                    ts_rec = per_ts.get(ts, {}) if isinstance(per_ts, dict) else {}
                    all_hits = ts_rec.get("all_hits", []) if isinstance(ts_rec, dict) else []
                    if isinstance(all_hits, list) and len(all_hits) > 1:
                        shown = all_hits[: max_multihit_candidates_per_ts]
                        parts = []
                        for c in shown:
                            if not isinstance(c, dict):
                                continue
                            if isinstance(c.get("pred"), (int, float)):
                                parts.append(f"{c.get('model')}[r{c.get('rounding')},pred={c.get('pred'):.4f}]")
                            else:
                                parts.append(f"{c.get('model')}[r{c.get('rounding')}]")
                        suffix = ""
                        if len(all_hits) > len(shown):
                            suffix = f" (+{len(all_hits)-len(shown)} more)"
                        multi_lines.append(f"- {ts}: {len(all_hits)} hits -> " + ", ".join(parts) + suffix)

                if multi_lines:
                    print("Multi-hit details (all correct candidates):")
                    for line in multi_lines:
                        print(line)
                    print("")

            print("----\n")
            count_printed += 1
