"""Rule-only ticket portfolios ranked by expected positional hits."""
from functools import cache
from math import comb, isfinite, lcm

from dynamix.naive_core import ANALYTIC_MODELS
from dynamix.order_stats import pmf
from opt.opt_strategies import compute_portfolio_economics


def _position_scores():
    # A common denominator preserves exact score ties across the two pools.
    denominator = lcm(comb(50, 5), comb(12, 2))
    scores = []
    for size, count in ((50, 5), (12, 2)):
        for k in range(1, count + 1):
            scores.append({ball: round(float(p) * denominator)
                           for ball, p in enumerate(pmf(k, size, count), 1) if p})
    return scores


@cache
def rule_tickets(budget, overlap):
    """Successively choose the best legal ticket, breaking ties lexicographically."""
    if budget < 1 or overlap < 0:
        return ()
    scores = _position_scores()
    ranked = [sorted(row, key=lambda x: (-row[x], x)) for row in scores]
    suffix = [0] * 8
    for pos in reversed(range(7)):
        suffix[pos] = suffix[pos + 1] + scores[pos][ranked[pos][0]]
    chosen = []
    # Even a permissive overlap setting must exclude identical tickets.
    limit = min(6, overlap)
    for _ in range(budget):
        best_score = -1
        best = None

        def search(prefix, score, matches):
            nonlocal best, best_score
            pos = len(prefix)
            if pos == 7:
                if score > best_score or (score == best_score and prefix < best):
                    best, best_score = prefix, score
                return
            for value in ranked[pos]:
                candidate_score = score + scores[pos][value]
                if candidate_score + suffix[pos + 1] < best_score:
                    break
                if pos not in (0, 5) and value <= prefix[-1]:
                    continue
                counts = tuple(n + (value == ticket[pos]) for n, ticket in zip(matches, chosen))
                if all(n <= limit for n in counts):
                    search(prefix + (value,), candidate_score, counts)

        search((), 0, (0,) * len(chosen))
        if best is None:
            break
        chosen.append(best)
    return tuple(chosen)


def analytic_reference(cfg, grid, eval_truth):
    models = sorted(set(grid.model).intersection(ANALYTIC_MODELS))
    if not models:
        return None
    result = dict(role="descriptive_control", selector="expected positional hits",
                  model=", ".join(models), eval_draw_ids=list(eval_truth),
                  max_tickets=cfg.max_tickets_per_draw, max_overlap_k=cfg.max_overlap_k,
                  ticket_cost_eur=cfg.ticket_cost_eur, payout_by_hits=cfg.payout_by_hits,
                  status="unavailable")
    if not eval_truth or list(cfg.ts_list) != [f"TS_{i}" for i in range(1, 8)]:
        return dict(result, reason="Seven ordered positions and complete EVAL draws required")
    if not isfinite(cfg.ticket_cost_eur) or not all(isfinite(x) for x in cfg.payout_by_hits.values()):
        return dict(result, reason="Nonfinite ticket price or paytable")
    limit = 5 if cfg.max_overlap_k == 0 else 10
    if cfg.max_tickets_per_draw > limit:
        return dict(result, reason=f"Analytic search limit is {limit} tickets at overlap {cfg.max_overlap_k}")
    tickets = rule_tickets(cfg.max_tickets_per_draw, min(6, cfg.max_overlap_k))
    if not tickets or len(tickets) != cfg.max_tickets_per_draw:
        return dict(result, reason="Cannot fill the requested distinct-ticket budget under the overlap limit")
    totals = dict(cost_eur=0., gross_eur=0., net_eur=0.)
    draws = []
    for draw_id, truth in eval_truth.items():
        economics = compute_portfolio_economics(tickets, truth, payout_by_hits=cfg.payout_by_hits,
                                                ticket_cost_eur=cfg.ticket_cost_eur)
        draws.append(dict(dataset_index=draw_id, **economics))
        for field in totals:
            totals[field] += economics[field]
    return dict(result, status="measured", exposure="matched", tickets=tickets, draws=draws,
                actual_tickets=len(tickets)*len(draws), **totals)
