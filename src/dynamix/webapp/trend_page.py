"""Render runtime trend evidence for the Reports page."""

import csv
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from dynamix.run_trends import chart_points, reconcile, slowdown_warning


_COMMAND_LABELS = {"stat": "Backtest", "optimize": "Optimizer"}


def render_runtime_trends(cwd: Path, latest: dict[str, dict]) -> None:
    st.subheader("Runtime trends")
    try:
        history = reconcile(cwd)
    except (OSError, ValueError, RuntimeError):
        st.warning("The runtime trend could not be refreshed.")
        history = []

    try:
        points = chart_points(cwd)
    except (OSError, ValueError, csv.Error):
        st.warning("The runtime trend could not be read.")
        points = []

    if points:
        rows = pd.DataFrame(points)
        rows["command"] = rows["command"].map(_COMMAND_LABELS)
        chart = px.line(rows, x="started_utc", y="duration_seconds", color="command", markers=True,
                        hover_data=["status", "attempt_id"],
                        labels={"started_utc": "Start time (UTC)", "duration_seconds": "Runtime (seconds)",
                                "command": "Command", "status": "Status", "attempt_id": "Attempt ID"})
        st.plotly_chart(chart)
    else:
        st.info("No measured runtimes available.")

    for command, label in _COMMAND_LABELS.items():
        if command in latest and (warning := slowdown_warning(latest[command], history)) is not None:
            compared = ", ".join(warning.attempt_ids)
            st.warning(f"{label} took more than twice the comparable median of {warning.median_seconds:.2f} s. "
                       f"Compared attempts: {compared}.")
