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
    raw: Dict[str, Any] = field(default_factory=dict)

    def scoreboard_rows(self) -> List[Dict[str, Any]]:
        """One tidy dict per optimizer, sorted by name, with a verdict."""
        rows: List[Dict[str, Any]] = []
        for opt, m in sorted(self.scoreboard.items()):
            if not isinstance(m, dict):
                continue
            row = {
                "Optimizer": str(opt),
                ">=H rate": _f(m.get("realized_ge_H_rate")),
                "base rate": _f(m.get("base_rate_ge_H")),
                "net_eur": _f(m.get("net_eur")),
                "baseline_eur": _f(m.get("baseline_net_eur")),
                "edge_eur": _f(m.get("edge_eur")),
                "q_any ECE": _f(m.get("qany_ece")),
                "baseline_percentile": _f(m.get("baseline_percentile")),
                "exposure": m.get("exposure"),
                "evaluated_draws": m.get("evaluated_draws"),
                "planned_draws": m.get("planned_draws"),
                "verdict_reason": m.get("verdict_reason"),
            }
            if m.get("role") == "descriptive_control":
                row.update(role="descriptive_control", cost_eur=_f(m.get("cost_eur")),
                           gross_eur=_f(m.get("gross_eur")))
                row["Optimizer"] = "Naive-only greedy control"
                row["verdict"] = "Descriptive" if m.get("status") == "measured" else "Unavailable"
                row["verdict_reason"] = m.get("reason")
                rows.append(row)
                continue
            if "naive_comparison" in m:
                row["Observed vs naive"] = m["naive_comparison"]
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

    return SummaryView(
        ok=True,
        error=None,
        generated_at=data.get("generated_at"),
        opt_run_id=data.get("opt_run_id"),
        grid_run_id=data.get("grid_run_id"),
        scoreboard=scoreboard,
        baseline=baseline,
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
