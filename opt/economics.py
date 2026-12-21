"""Portfolio economics and seeded ticket sampling."""

from __future__ import annotations

import random
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from .opt_config import COMPARATOR_VERSION, OptConfig
from .opt_engine import Ticket


def realized_hits(ticket: Ticket, true_ticket: Ticket) -> int:
    n = min(len(ticket), len(true_ticket))
    return int(sum(1 for i in range(n) if int(ticket[i]) == int(true_ticket[i])))


def compute_portfolio_economics(
    tickets: List[Ticket],
    true_ticket: Ticket,
    *,
    payout_by_hits: Dict[int, float],
    ticket_cost_eur: float,
) -> Dict[str, float]:
    """Pure economics of one draw's portfolio against the realized truth.

    Each ticket pays out according to its OWN realized hit count; cost is one
    ``ticket_cost_eur`` per ticket. The single source of payout math for every strategy
    loop and the EV/ROI scoreboard (no duplication).

    Returns ``{gross_eur, cost_eur, net_eur, best_hits}`` where
    ``net_eur == gross_eur - cost_eur`` and ``best_hits`` is the max hits over the
    portfolio (0 if empty).
    """
    gross = 0.0
    best_hits = 0
    for t in tickets:
        h = realized_hits(t, true_ticket)
        if h > best_hits:
            best_hits = h
        gross += float(payout_by_hits.get(h, 0.0))
    cost = float(len(tickets)) * float(ticket_cost_eur)
    return {
        "gross_eur": float(gross),
        "cost_eur": float(cost),
        "net_eur": float(gross - cost),
        "best_hits": int(best_hits),
    }


def build_value_pools_from_grid(
    grid: pd.DataFrame, ts_list: List[str], steps: Optional[List[int]] = None
) -> Dict[str, List[int]]:
    """Per-position pools of observed ``true`` values, drawn from TRAIN steps only.

    Returns ``{ts: [observed_value, ...]}`` keeping duplicates so a uniform draw from the pool
    reproduces the empirical (frequency-weighted) distribution. Restrict to TRAIN ``steps`` to
    keep the baseline leakage-safe (never sample from EVAL truth).
    """
    df = grid
    if steps is not None:
        df = df[df["dataset_index"].isin(list(steps))]
    pools: Dict[str, List[int]] = {}
    for ts in ts_list:
        vals = df[df["ts"] == ts]["true"]
        pools[ts] = [int(v) for v in vals.tolist()]
    return pools


def sample_random_ticket(
    rng: random.Random, value_pools: Dict[str, List[int]], ts_list: List[str]
) -> Ticket:
    """Sample one ticket, choosing each position uniformly from its observed-value pool."""
    return tuple(int(rng.choice(value_pools[ts])) for ts in ts_list)


def evaluation_truth(grid, positions, eval_steps):
    """Validate repeated candidate labels and retain the slice planner's event order."""
    rows = grid.loc[grid.dataset_index.isin(eval_steps), ["dataset_index", "ts", "true"]]
    cells = rows.groupby(["dataset_index", "ts"]).true
    required = pd.MultiIndex.from_product([eval_steps, positions])
    values = cells.first().reindex(required)
    if (len(set(eval_steps)) != len(eval_steps) or rows.true.isna().any()
            or not cells.nunique().reindex(required).eq(1).all()
            or not np.isfinite(values).all() or not values.mod(1).eq(0).all()):
        raise ValueError("Missing or inconsistent integer truth for an EVAL draw and position")
    matrix = values.to_numpy().reshape(len(eval_steps), len(positions))
    return {int(i): tuple(map(int, row)) for i, row in zip(eval_steps, matrix)}


def random_ticket_baseline(
    cfg: OptConfig, value_pools: Dict[str, List[int]], *, seed: int,
    n_tickets: int, eval_truth: Dict[int, Ticket],
) -> Dict[str, Any]:
    """Select from TRAIN pools, then score each portfolio against its own EVAL truth."""
    from . import opt_strategies as runtime

    rng = random.Random(int(seed))
    ts_list = list(cfg.ts_list)
    portfolios = {}
    for index in eval_truth:
        # Advance past the historical simulated-truth slot to preserve seeded ticket streams.
        sample_random_ticket(rng, value_pools, ts_list)
        portfolios[index] = [sample_random_ticket(rng, value_pools, ts_list) for _ in range(n_tickets)]
    observations = []
    gross = 0.0
    cost = 0.0
    net = 0.0
    best_hits = 0
    best_hits_per_draw: List[int] = []
    for index, tickets in portfolios.items():
        econ = runtime.compute_portfolio_economics(
            tickets, eval_truth[index],
            payout_by_hits=cfg.payout_by_hits,
            ticket_cost_eur=cfg.ticket_cost_eur,
        )
        observations.append({"dataset_index": index, "profit": econ["net_eur"]})
        gross += econ["gross_eur"]
        cost += econ["cost_eur"]
        net += econ["net_eur"]
        bh = int(econ["best_hits"])
        best_hits_per_draw.append(bh)
        best_hits = max(best_hits, bh)
    n = len(eval_truth)
    return {
        "comparator_version": COMPARATOR_VERSION,
        "observations": observations,
        "gross_eur": float(gross),
        "cost_eur": float(cost),
        "net_eur": float(net),
        "best_hits": int(best_hits),
        "best_hits_per_draw": best_hits_per_draw,
        "draws": int(n),
        "n_tickets": int(n_tickets),
        "avg_net_per_draw": float(net / n) if n > 0 else 0.0,
    }


def baseline_distribution(cfg: OptConfig, value_pools: Dict[str, List[int]], *,
                          eval_truth: Dict[int, Ticket], include_equity: bool = False) -> Dict[str, Any]:
    """Total net EUR for seeds 0 through N-1 at the configured portfolio exposure."""
    from . import opt_strategies as runtime

    totals = []
    events = list(eval_truth)
    paths = np.empty((cfg.baseline_seeds, len(events))) if include_equity and events else None
    for seed in range(cfg.baseline_seeds):
        baseline = runtime.random_ticket_baseline(cfg, value_pools, seed=seed, eval_truth=eval_truth,
                                          n_tickets=cfg.max_tickets_per_draw)
        totals.append(baseline["net_eur"])
        if paths is not None:
            observations = baseline["observations"]
            values = np.asarray([row["profit"] for row in observations], dtype=float)
            if ([row["dataset_index"] for row in observations] != events
                    or baseline["n_tickets"] != cfg.max_tickets_per_draw
                    or not np.isfinite(values).all()):
                paths = None
            else:
                paths[seed] = np.cumsum(values)
    p5, p50, p95 = np.percentile(totals, [5, 50, 95], method="linear")
    result = {"comparator_version": COMPARATOR_VERSION, "n_seeds": len(totals), "p5": float(p5),
              "p50": float(p50), "p95": float(p95), "net_eur_by_seed": totals}
    if include_equity:
        band = {}
        if (paths is not None and np.isfinite(paths).all()
                and np.allclose(paths[:, -1], totals, rtol=1e-12, atol=1e-9)):
            lower, upper = np.percentile(paths, [5, 95], axis=0, method="linear")
            band = dict(events=events, first_seed=0, seeds=len(totals), tickets_per_draw=cfg.max_tickets_per_draw,
                        p5=lower.tolist(), p95=upper.tolist())
        result["equity_band"] = band
    return result
