"""Test fair 5/50 main draws and optional date-specific 2/10 and 2/12 star draws."""
import argparse
import hashlib
import io
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import binomtest

from dynamix import constants as C
from dynamix.data_utils import read_draw_csv, validate_draw_frame
from dynamix.order_stats import pmf

SEED = 15004
REPLICATES = 9999
ALPHA = .05
STAR_CHANGE = pd.Timestamp("2022-03-25")
RULES_SOURCE = "https://www.lotto.de/eurojackpot/produktaenderung-2022"
ASSUMPTION = ("Independent draws with five distinct, uniformly sampled main balls from 1–50. "
              "Star tests require accurate draw dates and use 2/10 before 25 March 2022 and 2/12 from that draw.")


def _holm(rows):
    largest = 0.
    measured = (r for r in rows if r["p_raw"] is not None)
    for rank, row in enumerate(sorted(measured, key=lambda r: r["p_raw"])):
        largest = max(largest, min(1., (len(rows) - rank) * row["p_raw"]))
        row["p_adjusted"] = largest
        row["conclusion"] = ("Deviation detected" if largest <= ALPHA
                             else "No deviation detected")


def analyze(data: bytes, name: str, *, verified_star_dates=False):
    start = time.perf_counter()
    if C.INDEX_MODE != "event":
        raise ValueError("Frequency analysis requires event mode to preserve one row per draw")
    raw = read_draw_csv(io.BytesIO(data))
    # Keep whole draws together. The marginal analysis is invariant to file order.
    if C.DATE_COL in raw:
        dates = pd.to_datetime(raw[C.DATE_COL], format=C.DATE_FORMAT, errors="raise")
        raw = raw.iloc[np.argsort(dates.to_numpy(), kind="stable")]
    if not {"TS_6", "TS_7"}.issubset(raw.columns):
        raise ValueError("Both star columns are required")
    frame = validate_draw_frame(raw, [f"TS_{i}" for i in range(1, 6)], logger=None)
    n = len(frame)
    if not n:
        raise ValueError("No draws available")
    rng = np.random.default_rng(SEED)
    rows = []
    for pool, era, subset, N, m, offset in (
        ("main", "all", frame, 50, 5, 0),
        ("star", "2/10", frame.loc[frame.index < STAR_CHANGE], 10, 2, 5),
        ("star", "2/12", frame.loc[frame.index >= STAR_CHANGE], 12, 2, 5),
    ):
        base = dict(pool=pool, era=era)
        reason = None
        if pool == "star":
            if not verified_star_dates:
                reason = "Star results are unavailable until draw dates are confirmed"
            elif subset.empty:
                reason = "No draws in era"
            else:
                mask = frame.index < STAR_CHANGE if N == 10 else frame.index >= STAR_CHANGE
                try:
                    subset = validate_draw_frame(raw.loc[mask], ["TS_6", "TS_7"], logger=None)
                except ValueError:
                    reason = "Check draw dates or star numbers for this era"
                if reason is None and subset["TS_7"].max() > N:
                    reason = "Check draw dates or star numbers for this era"
        if reason:
            for kind, targets in (("position", ("TS_6", "TS_7")), ("ball", range(1, N+1))):
                rows.extend(dict(base, kind=kind, target=t, observed=None, expected=None, statistic=None,
                                 method=None, p_raw=None, p_adjusted=None, conclusion=reason) for t in targets)
            continue
        n = len(subset)
        pool_counts = np.zeros(N, dtype=int)
        for k in range(1, m + 1):
            column = f"TS_{offset + k}"
            observed = np.bincount(subset[column].to_numpy(dtype=int), minlength=N + 1)[1:]
            pool_counts += observed
            probs = pmf(k, N, m)
            support = probs > 0
            expected = n * probs[support]
            statistic = float(np.sum((observed[support] - expected) ** 2 / expected))
            samples = rng.multinomial(n, probs[support], size=REPLICATES)
            simulated = np.sum((samples - expected) ** 2 / expected, axis=1)
            # Include ties to within floating point summation precision.
            exceed = int(np.count_nonzero(simulated >= statistic - 1e-12 * max(1., statistic)))
            rows.append(dict(base, kind="position", draws=n, target=column, observed=observed.tolist(),
                             expected=(n * probs).tolist(), statistic=statistic,
                             method="Pearson discrepancy; simulated multinomial upper tail",
                             exceedances=exceed, p_raw=(1 + exceed) / (1 + REPLICATES)))
        for ball, observed in enumerate(pool_counts, 1):
            value = int(observed)
            rows.append(dict(base, kind="ball", draws=n, target=ball, observed=value,
                             expected=n*m/N, statistic=value, probability=m/N,
                             method="Exact two-sided binomial (probability ordering)",
                             p_raw=float(binomtest(value, n, m/N).pvalue)))
    _holm(rows)
    findings = [f"{r['pool']} {r['kind']} {r['target']} ({r['era']})" for r in rows
                if r["p_adjusted"] is not None and r["p_adjusted"] <= ALPHA]
    return dict(schema_version=2, input_name=name, sha256=hashlib.sha256(data).hexdigest(),
                draws=len(frame), first_date=frame.index.min().date().isoformat(),
                last_date=frame.index.max().date().isoformat(), assumption=ASSUMPTION,
                rules_source=RULES_SOURCE, verified_star_dates=verified_star_dates,
                correction="Holm across 81 tests: 55 main, 12 earlier star, 14 later star. Unavailable slots count as p=1 for adjustment only.",
                alpha=ALPHA, seed=SEED, replicates=REPLICATES, resolution=1/(1+REPLICATES),
                position_vector="element x-1 corresponds to ball x",
                simulation_ties="upper tail inclusive within 1e-12 * max(1, observed discrepancy)",
                conclusion=("Deviation detected in " + ", ".join(findings) if findings
                            else "No marginal deviation detected among the tested positions and balls"),
                tests=rows, runtime_seconds=time.perf_counter() - start)


def matches_report(saved, computed):
    """Verify every scientific field against this input and the installed method."""
    if not isinstance(saved, dict):
        return False
    expected = dict(computed)
    expected.pop("runtime_seconds")
    supplied = dict(saved)
    runtime = supplied.pop("runtime_seconds", None)
    return (type(runtime) in (float, int) and np.isfinite(runtime) and runtime >= 0
            and expected == supplied)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="CSV containing complete draws")
    parser.add_argument("--output", type=Path, required=True, help="New report JSON file")
    parser.add_argument("--verified-star-dates", action="store_true",
                        help="I confirm the draw dates are correct. Include the star tests for each rules era.")
    args = parser.parse_args()
    try:
        report = analyze(args.input.read_bytes(), args.input.name, verified_star_dates=args.verified_star_dates)
        result = json.dumps(report, indent=2, allow_nan=False)
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(result + "\n")
    except (ValueError, OSError):
        parser.exit(2, "Fairness report unavailable. Check the input format and use a new output path.\n")
    print("Fairness report written.")


if __name__ == "__main__":
    main()
