"""MILP portfolio selection and evaluation."""

from __future__ import annotations

import time
from typing import Any, Dict, List, Tuple

import pandas as pd

from ..economics import compute_portfolio_economics
from ..opt_config import OptConfig
from ..opt_engine import ConditionalProbEngine, Ticket
from ._shared import StrategyResult, _p, _progress_report, _true_ticket_from_step, eval_summary, list_to_str, tickets_to_str
from .greedy import select_portfolio_greedy


def select_milp_sum_q(
    cfg: OptConfig,
    engine: ConditionalProbEngine,
    ticket_pool: List[Tuple[Ticket, float]],
    shortlists: Dict[str, List[Any]],
    *,
    max_tickets: int,
    max_overlap_k: int,
    hit_threshold: int,
) -> Tuple[List[Ticket], List[float], float]:
    from .. import opt_strategies as runtime

    if not runtime.HAS_PULP or runtime.pulp is None or not ticket_pool:
        return select_portfolio_greedy(
            cfg,
            engine,
            ticket_pool,
            shortlists,
            max_tickets=max_tickets,
            max_overlap_k=max_overlap_k,
            hit_threshold=hit_threshold,
        )

    pool = ticket_pool[: min(len(ticket_pool), int(cfg.milp_max_pool))]
    n = len(pool)
    qvals = [engine.score_ticket_q(pool[i][0], shortlists, hit_threshold) for i in range(n)]

    prob = runtime.pulp.LpProblem("ticket_select", runtime.pulp.LpMaximize)
    x = [runtime.pulp.LpVariable(f"x_{i}", cat=runtime.pulp.LpBinary) for i in range(n)]
    prob += runtime.pulp.lpSum(qvals[i] * x[i] for i in range(n))
    prob += runtime.pulp.lpSum(x) <= int(max_tickets)

    for i in range(n):
        ti = pool[i][0]
        for j in range(i + 1, n):
            tj = pool[j][0]
            if engine.overlap_positions(ti, tj) > int(max_overlap_k):
                prob += x[i] + x[j] <= 1

    prob.solve(runtime.pulp.PULP_CBC_CMD(msg=False))

    chosen: List[Ticket] = []
    for i in range(n):
        v = x[i].value()
        if v is not None and float(v) > 0.5:
            chosen.append(pool[i][0])

    # Deterministic fill
    ranked = chosen[:] + [t for (t, _) in ticket_pool if t not in chosen]
    tickets = engine.fill_to_k_deterministic(ranked, max_tickets=max_tickets, max_overlap_k=max_overlap_k)
    q_list = [engine.score_ticket_q(t, shortlists, hit_threshold) for t in tickets]
    q_any = engine.portfolio_q_any(q_list)
    return tickets, q_list, float(q_any)


def run_milp(
    cfg: OptConfig,
    opt_run_id: str,
    state: Dict[str, Any],
    grid: pd.DataFrame,
    engine: ConditionalProbEngine,
    eval_steps: List[int],
) -> StrategyResult:
    from .. import opt_strategies as runtime

    stage_name = "milp"
    st = state.setdefault("stages", {}).setdefault(stage_name, {"next_pos": 0, "rows": [], "diag_rows": []})
    next_pos = int(st.get("next_pos", 0))
    rows = list(st.get("rows", []))
    diag_rows = list(st.get("diag_rows", []))

    base = cfg.base_strategy_params()

    n_total = len(eval_steps)
    t_stage_start = time.monotonic()
    t_last_print = 0.0

    note = ""
    if not runtime.HAS_PULP:
        note = "pulp not installed; MILP will fall back to greedy."
    _p(
        f"[OPT][{stage_name}] start: resuming_pos={next_pos} | eval_steps={n_total}" + (f" | {note}" if note else ""),
        cfg=cfg,
    )

    for pos in range(next_pos, n_total):
        idx = int(eval_steps[pos])
        step_df = grid[grid["dataset_index"] == idx]
        if step_df.empty:
            st["next_pos"] = pos + 1
            continue

        shortlists = engine.build_shortlists_for_step(step_df, shortlist_m=int(base["shortlist_m"]))
        pool = engine.build_ticket_pool_beam(shortlists, beam=int(base["beam"]))

        tickets, q_list, q_any = runtime.select_milp_sum_q(
            cfg,
            engine,
            pool,
            shortlists,
            max_tickets=int(cfg.max_tickets_per_draw),
            max_overlap_k=int(base["max_overlap_k"]),
            hit_threshold=int(base["hit_threshold"]),
        )

        true_ticket = _true_ticket_from_step(step_df, cfg.ts_list)
        econ = compute_portfolio_economics(
            tickets,
            true_ticket,
            payout_by_hits=cfg.payout_by_hits,
            ticket_cost_eur=cfg.ticket_cost_eur,
        )
        step_profit = float(econ["net_eur"])
        max_hits = int(econ["best_hits"])

        rows.append({"dataset_index": idx, "tickets": int(len(tickets)), "profit": step_profit, "max_hits": max_hits})
        diag_rows.append(
            {
                "optimizer": stage_name,
                "dataset_index": idx,
                "tickets_count": int(len(tickets)),
                "tickets": tickets_to_str(tickets),
                "q_per_ticket": list_to_str(q_list),
                "q_any": float(q_any),
                "hit_threshold": int(base["hit_threshold"]),
                "realized_max_hits": int(max_hits),
                "success_ge_H": int(1 if max_hits >= int(base["hit_threshold"]) else 0),
                "profit": float(step_profit),
                "arm": "",
            }
        )

        st["next_pos"] = pos + 1
        st["rows"] = rows
        st["diag_rows"] = diag_rows

        t_last_print = _progress_report(
            cfg=cfg,
            stage_name=stage_name,
            pos_done=pos + 1,
            pos_total=n_total,
            t_stage_start=t_stage_start,
            t_last_print=t_last_print,
            force=False,
        )

    _progress_report(
        cfg=cfg,
        stage_name=stage_name,
        pos_done=n_total,
        pos_total=n_total,
        t_stage_start=t_stage_start,
        t_last_print=t_last_print,
        force=True,
    )

    state["stages"][stage_name] = st
    summary = eval_summary(rows, cfg)
    if not runtime.HAS_PULP:
        summary["note"] = "MILP requested but pulp not installed; fell back to greedy selection."
    return StrategyResult(state=state, summary=summary, diag_rows=diag_rows)
