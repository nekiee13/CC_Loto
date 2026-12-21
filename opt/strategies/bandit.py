"""Seeded bandit portfolio selection and evaluation."""

from __future__ import annotations

import time
from typing import Any, Dict, List

import numpy as np
import pandas as pd

from ..economics import compute_portfolio_economics
from ..opt_config import OptConfig
from ..opt_engine import ConditionalProbEngine
from ._shared import StrategyResult, _p, _progress_report, _true_ticket_from_step, eval_summary, list_to_str, tickets_to_str
from .greedy import select_portfolio_greedy


def run_bandit(
    cfg: OptConfig,
    opt_run_id: str,
    state: Dict[str, Any],
    grid: pd.DataFrame,
    engine: ConditionalProbEngine,
    eval_steps: List[int],
) -> StrategyResult:
    stage_name = "bandit"
    st = state.setdefault("stages", {}).setdefault(
        stage_name, {"next_pos": 0, "rows": [], "diag_rows": [], "alpha": {}, "beta": {}}
    )
    next_pos = int(st.get("next_pos", 0))
    rows = list(st.get("rows", []))
    diag_rows = list(st.get("diag_rows", []))

    rng = np.random.RandomState(int(cfg.seed))
    arms = cfg.bandit_arms
    alpha = dict(st.get("alpha", {}))
    beta = dict(st.get("beta", {}))
    for a in arms:
        alpha.setdefault(a["name"], 1.0)
        beta.setdefault(a["name"], 1.0)

    def choose_arm() -> Dict[str, Any]:
        best = arms[0]
        best_s = -1.0
        for a in arms:
            s = float(rng.beta(float(alpha[a["name"]]), float(beta[a["name"]])))
            if s > best_s:
                best_s = s
                best = a
        return best

    n_total = len(eval_steps)
    t_stage_start = time.monotonic()
    t_last_print = 0.0
    _p(f"[OPT][{stage_name}] start: resuming_pos={next_pos} | eval_steps={n_total} | arms={len(arms)}", cfg=cfg)

    for pos in range(next_pos, n_total):
        idx = int(eval_steps[pos])
        step_df = grid[grid["dataset_index"] == idx]
        if step_df.empty:
            st["next_pos"] = pos + 1
            continue

        arm = choose_arm()

        shortlists = engine.build_shortlists_for_step(step_df, shortlist_m=int(arm["shortlist_m"]))
        pool = engine.build_ticket_pool_beam(shortlists, beam=int(arm["beam"]))

        tickets, q_list, q_any = select_portfolio_greedy(
            cfg,
            engine,
            pool,
            shortlists,
            max_tickets=int(cfg.max_tickets_per_draw),
            max_overlap_k=int(arm["max_overlap_k"]),
            hit_threshold=int(arm["hit_threshold"]),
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
        success = bool(max_hits >= int(arm["hit_threshold"]))
        if success:
            alpha[arm["name"]] = float(alpha[arm["name"]]) + 1.0
        else:
            beta[arm["name"]] = float(beta[arm["name"]]) + 1.0

        rows.append(
            {"dataset_index": idx, "tickets": int(len(tickets)), "profit": step_profit, "max_hits": max_hits, "arm": arm["name"]}
        )
        diag_rows.append(
            {
                "optimizer": stage_name,
                "dataset_index": idx,
                "tickets_count": int(len(tickets)),
                "tickets": tickets_to_str(tickets),
                "q_per_ticket": list_to_str(q_list),
                "q_any": float(q_any),
                "hit_threshold": int(arm["hit_threshold"]),
                "realized_max_hits": int(max_hits),
                "success_ge_H": int(1 if success else 0),
                "profit": float(step_profit),
                "arm": arm["name"],
            }
        )

        st["next_pos"] = pos + 1
        st["rows"] = rows
        st["diag_rows"] = diag_rows
        st["alpha"] = alpha
        st["beta"] = beta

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
    summary["final_arm_posteriors"] = {k: {"alpha": float(alpha[k]), "beta": float(beta[k])} for k in alpha}
    return StrategyResult(state=state, summary=summary, diag_rows=diag_rows)
