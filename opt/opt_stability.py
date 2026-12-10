"""Historical strategy evidence from Stage 3 walk-forward fold rows."""
from __future__ import annotations

from math import isfinite
from statistics import mean, pstdev


def _finite(value):
    return type(value) in (int, float) and isfinite(value)


def collect_fold_evidence(rows, planned_folds, strategies, max_width_per_draw):
    """Align U1/U2 evidence to the plan, retaining one slot for every requested strategy and fold."""
    folds = sorted(planned_folds)
    candidates = sorted(strategies)
    if len(set(folds)) != len(folds) or len(set(candidates)) != len(candidates):
        raise ValueError("duplicate fold or strategy in evaluation plan")
    by_key = {}
    for row in rows:
        key = row["fold"], row["strategy"]
        if key in by_key:
            raise ValueError(f"duplicate fold/strategy row: {key}")
        if key[0] not in folds or key[1] not in candidates:
            raise ValueError(f"unplanned fold/strategy row: {key}")
        by_key[key] = row
    return {
        candidate: [_fold_evidence(fold, by_key.get((fold, candidate)), max_width_per_draw)
                    for fold in folds]
        for candidate in candidates
    }


def _fold_evidence(fold, row, max_width_per_draw):
    """Keep economic coverage, interval quality and portfolio calibration observable separately."""
    data = dict(fold=fold, edge_eur=None, draws=None, ece=None, positive_vote=False,
                exclusion_reason=None, interval_reason=None, calibration_reason=None)
    if row is None:
        data["exclusion_reason"] = "Strategy absent from planned fold"
        return data
    draws = row.get("planned_draws")
    if (row.get("included") is not True or row.get("exposure") != "matched"
            or row.get("sample_status") != "valid" or type(draws) is not int or draws <= 0
            or row.get("evaluated_draws") != draws or not _finite(row.get("edge_eur"))):
        data["exclusion_reason"] = row.get("exclusion_reason") or "Incomplete or invalid economic evidence"
        return data
    data.update(draws=draws, edge_eur=row["edge_eur"])

    low, high = row.get("edge_eur_ci_low"), row.get("edge_eur_ci_high")
    if not (_finite(low) and _finite(high)) or low > high:
        data["interval_reason"] = "Unavailable or invalid edge interval"
    elif low <= 0:
        data["interval_reason"] = "Lower edge bound reaches or falls below zero"
    elif draws < 10:
        data["interval_reason"] = "Fewer than ten evaluated draws"
    elif high == low:
        data["interval_reason"] = "Zero-width edge interval"
    elif high - low > max_width_per_draw * draws:
        data["interval_reason"] = "Edge interval exceeds the fold width limit"
    else:
        data["positive_vote"] = True

    ece = row.get("qany_ece")
    if row.get("calibration_available") is True and _finite(ece) and 0 <= ece <= 1:
        data["ece"] = ece
    else:
        data["calibration_reason"] = "Strategy portfolio calibration unavailable"
    return data


def _candidate(strategy, evidence, max_ece):
    planned = len(evidence)
    economic = [r for r in evidence if r["edge_eur"] is not None]
    measured_ece = [r["ece"] for r in evidence if r["ece"] is not None]
    votes = sum(r["positive_vote"] for r in evidence)
    bounded = []
    for row in economic:
        edge, draws = row["edge_eur"], row["draws"]
        row["edge_eur_per_draw"] = edge / draws
        row["bounded_edge"] = edge / (draws + abs(edge))
        bounded.append(row["bounded_edge"])
    coverage = planned >= 2 and len(bounded) == planned
    avg = mean(bounded) if coverage else None
    dispersion = pstdev(bounded) if coverage else None
    ece = mean(measured_ece) if planned and len(measured_ece) == planned else None
    score = avg - 0.5 * dispersion - ece if coverage and ece is not None else None
    ci_pass = planned >= 2 and votes * 2 > planned
    cal_pass = ece is not None and ece <= max_ece
    stable = score is not None and score > 0
    if score is None:
        why = "Score unavailable. At least two planned folds and complete economics and calibration are required."
    else:
        why = f"Stability {score:.8g} {'passes' if stable else 'fails'} the strict zero floor."
    gates = {
        "ci_majority": dict(passed=ci_pass, reason=f"{votes}/{planned} qualifying intervals. "
                            "A strict majority and at least two planned folds are required."),
        "calibration": dict(passed=cal_pass, reason="Incomplete strategy calibration." if ece is None
                            else f"Mean fold ECE {ece:.8g} {'meets' if cal_pass else 'exceeds'} the {max_ece:g} limit."),
        "stability": dict(passed=stable, reason=why),
    }
    return dict(strategy=strategy, planned_folds=planned, economic_folds=len(economic),
                calibrated_folds=len(measured_ece), positive_votes=votes, mean_bounded_edge=avg,
                population_sd_bounded_edge=dispersion, mean_fold_ece=ece, score=score,
                unavailable_reason=why if score is None else None, folds=evidence, gates=gates,
                eligible=all(g["passed"] for g in gates.values()))


def evaluate_strategies(rows, planned_folds, strategies, *, max_width_per_draw, max_ece):
    """Evaluate the complete planned comparison independently of input order."""
    aligned = collect_fold_evidence(rows, planned_folds, strategies, max_width_per_draw)
    candidates = [_candidate(name, evidence, max_ece) for name, evidence in aligned.items()]
    passing = [candidate for candidate in candidates if candidate["eligible"]]
    best = max((candidate["score"] for candidate in passing), default=None)
    leaders = [candidate["strategy"] for candidate in passing if candidate["score"] == best]
    status = "none" if not leaders else "tied" if len(leaders) > 1 else "recommended"
    reasons = {"none": "No evaluated strategy passed every gate.",
               "tied": "These strategies passed every gate and tied for the highest unrounded score.",
               "recommended": "Highest unrounded score among strategies passing every gate."}
    return dict(status=status, recommended_strategies=leaders, reason=reasons[status],
                candidates=candidates, candidate_count=len(candidates),
                formula=dict(name="bounded fold edge stability", version="1", units="dimensionless",
                             definition="mean(bounded edge) - 0.5 * population SD(bounded edge) - mean(fold ECE)",
                             bounded_edge="x/(1+abs(x)); x = total edge EUR / draws / (1 EUR per draw)",
                             fold_weight="equal", dispersion_weight=0.5, calibration_weight=1.,
                             scale_eur_per_draw=1., domain_bounds=[-2.5, 1.]),
                policy=dict(score_floor_exclusive=0., max_ece_inclusive=max_ece, minimum_folds=2,
                            majority_denominator="planned folds", minimum_vote_draws=10,
                            max_width_eur_per_draw=max_width_per_draw, required_coverage="complete"))
