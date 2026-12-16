# ------------------------
# src/dynamix/webapp/optimize_results.py
# ------------------------
"""
Optimizer summary / scoreboard parser for the GUI (V1.1).

Turns the optimizer's ``summary_current.json`` (written by
``opt_diagnostics.write_final_summary`` under ``Output/Reports/Optimization/``) into tidy
per-optimizer rows with the recorded verdict and available uncertainty estimates.

Pure and Streamlit-free. Missing / malformed files degrade to an empty view instead of raising.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class SummaryView:
    ok: bool
    error: Optional[str] = None
    generated_at: Optional[str] = None
    opt_run_id: Optional[str] = None
    grid_run_id: Optional[str] = None
    scoreboard: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    baseline: Dict[str, Any] = field(default_factory=dict)
    permutation_rows: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    permutation_status: str = "Historical summary has no permutation identity."
    raw: Dict[str, Any] = field(default_factory=dict)

    def scoreboard_rows(self) -> List[Dict[str, Any]]:
        """One tidy dict per optimizer, sorted by name, with a verdict."""
        rows: List[Dict[str, Any]] = []
        for opt, m in sorted(self.scoreboard.items()):
            if not isinstance(m, dict):
                continue
            row = {
                "Optimizer": str(opt),
                "comparator": self.raw.get("comparator_version", "Historical simulated-draw control"),
                ">=H rate": _f(m.get("realized_ge_H_rate")),
                "base rate": _f(m.get("base_rate_ge_H")),
                "net_eur": _f(m.get("net_eur")),
                "baseline_eur": _f(m.get("baseline_net_eur")),
                "edge_eur": _f(m.get("edge_eur")),
                "q_any ECE": _f(m.get("qany_ece")),
                "baseline_percentile": _f(m.get("baseline_percentile")),
                "permutation_p": self.permutation_rows.get(opt, {}).get("permutation_p"),
                "valid_shuffles": self.permutation_rows.get(opt, {}).get("valid"),
                "exposure": m.get("exposure"),
                "evaluated_draws": m.get("evaluated_draws"),
                "planned_draws": m.get("planned_draws"),
                "verdict_reason": m.get("verdict_reason"),
            }
            if m.get("role") == "descriptive_control":
                row.update(role="descriptive_control", cost_eur=_f(m.get("cost_eur")),
                           gross_eur=_f(m.get("gross_eur")))
                row["Optimizer"] = ("Analytic reference" if opt == "analytic_reference"
                                    else "Naive-only greedy control")
                if opt == "analytic_reference":
                    row["actual_tickets"] = m.get("actual_tickets")
                    row["summary"] = m.get("model")
                row["verdict"] = "Descriptive" if m.get("status") == "measured" else "Unavailable"
                row["verdict_reason"] = m.get("reason")
                rows.append(row)
                continue
            if "naive_comparison" in m:
                row["Observed vs naive"] = m["naive_comparison"]
            if "analytic_comparison" in m:
                row["Observed vs analytic"] = m["analytic_comparison"]
                row["net minus analytic (EUR)"] = m.get("observed_net_minus_analytic_eur")
                row["actual_tickets"] = m.get("actual_tickets")
                row["cost_eur"] = _f(m.get("cost_eur"))
            for metric in ("net_eur", "edge_eur", "realized_rate"):
                for side in ("low", "high"):
                    key = f"{metric}_ci_{side}"
                    row[key] = _f(m.get(key))
            label = m.get("verdict")
            if m.get("calibration_available") is False:
                row["q_any ECE"] = None
            if m.get("sample_status") == "invalid":
                for key in (">=H rate", "net_eur", "edge_eur", "q_any ECE"):
                    row[key] = None
            valid_label = label in ("UNCERTAIN", "NO_EDGE", "WEAK_EDGE", "ROBUST_EDGE")
            has_interval = all(row[f"edge_eur_ci_{s}"] is not None for s in ("low", "high"))
            row["verdict"] = label if valid_label and (has_interval or label == "UNCERTAIN") else "Unavailable"
            rows.append(row)
        return rows

    def detector_caption(self) -> str:
        stamp = self.raw.get("detector_calibration")
        if not isinstance(stamp, dict):
            return "Detector calibration evidence unavailable for this historical summary."
        return (f"Synthetic detector suite {stamp.get('suite', 'unknown')} · "
                f"{stamp.get('state', 'unavailable')} at summary creation. "
                f"Tested profile: {stamp.get('tested_profile', 'unknown')}. "
                f"Last verified pair pass: {stamp.get('last_pass') or 'unavailable'}. "
                f"Power report: {stamp.get('power_report', 'unavailable')}.")

    def any_edge(self) -> bool:
        return any(r["verdict"] in ("WEAK_EDGE", "ROBUST_EDGE") for r in self.scoreboard_rows())


def _f(v: Any) -> Optional[float]:
    try:
        value = float(v)
        return value if math.isfinite(value) else None
    except (TypeError, ValueError, OverflowError):
        return None


@dataclass(frozen=True)
class PermutationEvidence:
    rows: dict
    status: str
    source: str | None = None
    digest: str | None = None


def _finite_edge(value):
    return type(value) in (float, int) and math.isfinite(value)


def _permutation_rows(payload, data, scoreboard):
    if payload["experiment"].get("comparator_version") != data.get("comparator_version"):
        raise ValueError("incompatible comparator version")
    master_seed = payload["master_seed"]
    if type(master_seed) is not int:
        raise ValueError("invalid permutation seed")
    k = payload["replicates"]
    rows = payload["scoreboard"]
    expected = {s for s, m in scoreboard.items() if m.get("role") != "descriptive_control"}
    if type(k) is not int or k < 1 or not expected.issubset(rows):
        raise ValueError("invalid strategy coverage or replicate count")
    for strategy in expected:
        row = rows[strategy]
        obs = row["observed_edge_eur"]
        observed = row["observed"]
        if observed["status"] == "valid":
            if not _finite_edge(obs) or observed["edge_eur"] != obs or _f(scoreboard[strategy].get("edge_eur")) != obs:
                raise ValueError("observed edge mismatch")
        elif observed["status"] not in ("failed", "unavailable") or obs is not None or observed["edge_eur"] is not None:
            raise ValueError("invalid observed comparison")
        trials = row["shuffled"]
        valid = [trial["edge_eur"] for trial in trials if trial["status"] == "valid"]
        failed = sum(trial["status"] == "failed" for trial in trials)
        unavailable = sum(trial["status"] == "unavailable" for trial in trials)
        if (len(trials) != k or row["planned"] != k or len(valid) != row["valid"]
                or failed != row["failed"] or unavailable != row["unavailable"]
                or len(valid) + failed + unavailable != k):
            raise ValueError("inconsistent comparison counts")
        if any(not _finite_edge(edge) for edge in valid):
            raise ValueError("invalid shuffled edge")
        tail = sum(edge >= obs for edge in valid) if obs is not None else None
        ties = valid.count(obs) if obs is not None else None
        if row["tail_count"] != tail or row["tie_count"] != ties:
            raise ValueError("invalid upper-tail counts")
        complete = len(valid) == k and observed["status"] == "valid"
        p = row["permutation_p"]
        if complete:
            if row["status"] != "complete" or not _finite_edge(p) or p != (1 + tail) / (1 + k):
                raise ValueError("invalid permutation result")
        elif row["status"] != "incomplete" or p is not None:
            raise ValueError("incomplete comparison")
    caption = (f"Master seed {master_seed}. Whole draws shuffled independently within TRAIN and EVAL. Planned {k} per strategy. "
               "The upper-tail p-value counts shuffled edges at least as large as observed, "
               "including the observed comparison once. Blank p-values indicate incomplete comparisons.")
    return {strategy: rows[strategy] for strategy in sorted(expected)}, caption


def read_permutation(directory: Path, data: dict, scoreboard: dict) -> PermutationEvidence:
    """Capture the newest matching control. Older matches contribute only to the count."""
    fingerprint = data.get("grid_fingerprint")
    if isinstance(fingerprint, dict) and "permutation_arm" in fingerprint:
        return PermutationEvidence({}, "Permutation evidence requires an ordinary optimizer summary.")
    identity = data.get("permutation_experiment_identity")
    if not identity:
        return PermutationEvidence({}, "Permutation evidence unavailable for this historical or resumed summary.")
    paths = []
    unreadable = False
    for path in directory.glob("control_*.json"):
        try:
            paths.append((path.stat().st_mtime_ns, path.name, path))
        except OSError:
            unreadable = True
    matching = 0
    selected = None
    for _, name, path in sorted(paths, reverse=True):
        try:
            raw = path.read_bytes()
            report = json.loads(raw)
            payload = report["scientific"]
            if report["control"] != "permutation" or payload["experiment"]["identity"] != identity:
                continue
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            unreadable = True
            continue
        matching += 1
        if selected is None:
            selected = payload, name, hashlib.sha256(raw).hexdigest()
    if selected:
        payload, name, digest = selected
        try:
            rows, caption = _permutation_rows(payload, data, scoreboard)
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
            rows, caption = {}, "Matching permutation evidence is invalid."
        return PermutationEvidence(rows, f"Matching controls: {matching}. Showing newest. {caption}", name, digest)
    if unreadable:
        return PermutationEvidence({}, "Permutation evidence is unreadable or has no matching identity.")
    if paths:
        return PermutationEvidence({}, "Available permutation controls belong to other grids, settings or product versions.")
    return PermutationEvidence({}, "No permutation control has been published for this summary.")


def load_summary(path: Path) -> SummaryView:
    """Load and parse an optimizer ``summary_current.json``. Never raises."""
    path = Path(path)
    if not path.exists():
        return SummaryView(ok=False, error=f"{path.name} not found. Run an optimize first.")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        return SummaryView(ok=False, error=f"Could not read summary: {e!r}")
    if not isinstance(data, dict):
        return SummaryView(ok=False, error="Summary file is not in the expected format.")

    scoreboard = data.get("scoreboard")
    if not isinstance(scoreboard, dict):
        scoreboard = {}
    baseline = data.get("baseline")
    if not isinstance(baseline, dict):
        baseline = {}

    control = read_permutation(path.parent, data, scoreboard)
    return SummaryView(
        ok=True,
        error=None,
        generated_at=data.get("generated_at"),
        opt_run_id=data.get("opt_run_id"),
        grid_run_id=data.get("grid_run_id"),
        scoreboard=scoreboard,
        baseline=baseline,
        permutation_rows=control.rows,
        permutation_status=control.status,
        raw=data,
    )


def _default_opt_dir() -> Path:
    from dynamix import constants as C

    return Path(C.OUTPUT_REPORTS_DIR) / "Optimization"


def latest_summary(opt_dir: Optional[Path] = None) -> Optional[Path]:
    """Path to the newest optimizer summary, or ``None``.

    Prefers ``summary_current.json`` (always the latest); otherwise the newest ``summary_*.json``
    history file by mtime.
    """
    opt_dir = Path(opt_dir) if opt_dir is not None else _default_opt_dir()
    if not opt_dir.exists():
        return None
    current = opt_dir / "summary_current.json"
    if current.exists():
        return current
    history = list(opt_dir.glob("summary_*.json"))
    if not history:
        return None
    return max(history, key=lambda p: p.stat().st_mtime)


def latest_walkforward(opt_dir: Optional[Path] = None) -> Optional[Path]:
    """Completed invocations publish their JSON last. Fold-local files are invisible here."""
    root = _default_opt_dir() if opt_dir is None else Path(opt_dir)
    return max(root.glob("walkforward_summary_*.json"),
               key=lambda p: (p.stat().st_mtime_ns, p.name), default=None)
