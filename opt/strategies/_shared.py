"""Shared optimizer result, reporting, and truth helpers."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import pandas as pd

from dynamix.progress import emit_progress

from ..opt_config import OptConfig
from ..opt_engine import Ticket


@dataclass
class StrategyResult:
    state: Dict[str, Any]
    summary: Dict[str, Any]
    diag_rows: List[Dict[str, Any]]


def _p(msg: str, *, cfg: OptConfig) -> None:
    """Console print with flush; honors cfg.quiet."""
    if bool(getattr(cfg, "quiet", False)):
        return
    print(msg, flush=True)


def _fmt_hms(seconds: float) -> str:
    s = max(0.0, float(seconds))
    hh = int(s // 3600)
    mm = int((s % 3600) // 60)
    ss = int(s % 60)
    if hh > 0:
        return f"{hh:d}:{mm:02d}:{ss:02d}"
    return f"{mm:d}:{ss:02d}"


def _progress_report(
    *,
    cfg: OptConfig,
    stage_name: str,
    pos_done: int,
    pos_total: int,
    t_stage_start: float,
    t_last_print: float,
    force: bool = False,
) -> float:
    """Emit a progress line every cfg.progress_every iterations (or when forced).

    Returns:
        new_last_print_time
    """
    every = int(getattr(cfg, "progress_every", 25) or 25)
    every = max(1, every)

    now = time.monotonic()
    should_print = force or (pos_done <= 1) or (pos_done >= pos_total) or (pos_done % every == 0)
    if not should_print:
        return t_last_print

    pct = (100.0 * float(pos_done) / float(max(1, pos_total)))
    elapsed = now - t_stage_start

    eta_s: Optional[float] = None
    if bool(getattr(cfg, "progress_show_eta", True)) and pos_done > 0 and pos_total > 0:
        rate = elapsed / float(max(1, pos_done))
        remaining = float(max(0, pos_total - pos_done))
        eta_s = rate * remaining

    if eta_s is None:
        _p(
            f"[OPT][{stage_name}] progress: {pos_done}/{pos_total} ({pct:5.1f}%) | elapsed={_fmt_hms(elapsed)}",
            cfg=cfg,
        )
    else:
        _p(
            f"[OPT][{stage_name}] progress: {pos_done}/{pos_total} ({pct:5.1f}%) | elapsed={_fmt_hms(elapsed)} | eta={_fmt_hms(eta_s)}",
            cfg=cfg,
        )

    if not bool(getattr(cfg, "quiet", False)):
        emit_progress(f"opt-{stage_name}", pos_done, pos_total, eta_s)
    return now


def ticket_to_str(t: Ticket) -> str:
    return "-".join(str(int(x)) for x in t)


def tickets_to_str(tickets: List[Ticket]) -> str:
    return " | ".join(ticket_to_str(t) for t in tickets)


def list_to_str(xs: List[float], precision: int = 6) -> str:
    return "[" + ",".join(f"{float(x):.{precision}f}" for x in xs) + "]"


def eval_summary(per_draw_rows: List[Dict[str, Any]], cfg: OptConfig) -> Dict[str, Any]:
    df = pd.DataFrame(per_draw_rows).sort_values("dataset_index").reset_index(drop=True)
    if df.empty:
        return {"error": "no rows"}

    df["cum_profit"] = df["profit"].cumsum()
    df["cum_max"] = df["cum_profit"].cummax()
    df["drawdown"] = df["cum_profit"] - df["cum_max"]

    total_cost = float((df["tickets"].astype(float) * float(cfg.ticket_cost_eur)).sum())
    total_profit = float(df["profit"].sum())
    roi_total = (total_profit / total_cost) if total_cost > 0 else 0.0

    return {
        "rows": int(len(df)),
        "total_profit": float(total_profit),
        "total_cost": float(total_cost),
        "roi_total": float(roi_total),
        "avg_profit_per_draw": float(df["profit"].mean()),
        "worst_drawdown": float(df["drawdown"].min()),
        "avg_tickets_per_draw": float(df["tickets"].mean()),
        "max_hits_observed": int(df["max_hits"].max()),
    }


def _true_ticket_from_step(step_df: pd.DataFrame, ts_list: List[str]) -> Ticket:
    return tuple(int(step_df[step_df["ts"] == ts]["true"].iloc[0]) for ts in ts_list)
