# ------------------------
# src/dynamix/webapp/app.py
# ------------------------
"""
DynaMix Streamlit GUI — app shell + Home/Status (G1.2, G2.2).

This is the only webapp module that imports Streamlit; run it via ``streamlit run`` (through
``dynamix-gui`` or the repo-root ``app.py`` shim), not by importing it. All logic lives in the
Streamlit-free helper modules (``state.py`` now; ``runner.py``/``results.py`` in later epics);
the pages here are thin views. Later epics fill in the Data/Train/Forecast bodies.
"""
from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
from typing import Callable, Dict, Optional

import pandas as pd
import streamlit as st

from dynamix.range_diagnostics import WARNING_PREFIX
from dynamix.webapp import audit_results
from dynamix.webapp import charts_data
from dynamix.webapp import data_io
from dynamix.webapp import optimize_results
from dynamix.webapp import report_io
from dynamix.webapp import results as forecast_results
from dynamix.webapp import runner
from dynamix.webapp import state as project_state

APP_TITLE = "DynaMix Lottery Forecasting"


# ----------------------------------------------------------------------
# Sidebar status panel (G2.2)
# ----------------------------------------------------------------------
def _render_status(status: "project_state.ProjectStatus") -> None:
    st.sidebar.subheader("Project status")

    def light(ok: bool, label: str) -> None:
        st.sidebar.write(f"{'🟢' if ok else '🔴'} {label}")

    light(status.data_exists and status.data_rows > 0, f"Draws: {status.data_rows}")
    light(status.has_training, "Training done" if status.has_training else "No training yet")
    light(status.has_forecast, "Forecast ready" if status.has_forecast else "No forecast yet")
    light(status.models_installed, "Models installed" if status.models_installed else "Models missing")
    gpu = status.device_label.startswith("GPU")
    st.sidebar.write(f"{'🟢' if gpu else '⚪'} Device: {status.device_label}")
    st.sidebar.caption(f"Next: {status.next_step()}")


# ----------------------------------------------------------------------
# Pages
# ----------------------------------------------------------------------
def _render_audit(record: dict, label: str) -> None:
    statuses = {"success": "Succeeded", "failed": "Failed", "stopped": "Stopped",
                "running": "Did not finish or is still running"}
    st.markdown(f"**{label}**")
    st.write(statuses[record["status"]])
    st.caption(f"Started {record['started_utc'].replace('T', ' ').removesuffix('+00:00')} UTC")
    runtime, warnings = st.columns(2)
    duration = record.get("duration_seconds")
    count = record.get("warning_count")
    runtime.metric("Runtime", f"{duration:.2f} s" if duration is not None else "Unavailable")
    warnings.metric("Warnings", str(count) if count is not None else "Unavailable")
    for key, title in (("observed_families", "Observed families"), ("selected_families", "Selected families"),
                       ("strategies", "Strategies")):
        values = record.get(key)
        if values is not None:
            st.caption(f"{title} · {', '.join(values) or 'None observed'}")
        elif key == "observed_families":
            st.caption("Observed families · Unavailable")
    st.download_button(f"Download {label.lower()} audit JSON", data=audit_results.download_bytes(record),
                       file_name=f"audit-{record['attempt_id']}.json", mime="application/json",
                       key=f"audit_download_{record['command']}")


def _render_audits(*, show_location_note: bool = False) -> dict[str, dict]:
    st.subheader("Latest run audits")
    if show_location_note:
        st.caption("Optimizer runs launched from another working directory keep their audits there and are not shown here.")
    history, unreadable = audit_results.read_history(runner._repo_root())
    latest = audit_results.latest_attempts(history)
    if unreadable:
        st.warning("Some audit records could not be read.")
    if not latest:
        st.info("No run audits available.")
    for command, label in (("stat", "Backtest"), ("optimize", "Optimizer")):
        if command in latest:
            _render_audit(latest[command], label)
    return latest


def page_home(status: "project_state.ProjectStatus") -> None:
    st.header("Home")
    st.write(
        "Welcome. This app learns from past draws and forecasts the next one. "
        "Follow the steps in the sidebar, top to bottom."
    )

    if not status.data_exists or status.data_rows == 0:
        st.info("No draws found yet. Open the **Data** page to add your draws (Step 1).")
    if not status.models_installed:
        st.warning(
            "The forecasting models are not installed, so forecasts will show **N/A**. "
            "Install them with `pip install -e .[models]`, or see Troubleshooting in the manual."
        )

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Draws", status.data_rows)
    c2.metric("Last draw", status.data_last_date or "—")
    c3.metric("Latest training", status.statgrid_run or "none")
    c4.metric("Device", status.device_label)

    st.subheader("Your next step")
    st.success(status.next_step())
    _render_audits()


def page_health() -> None:
    from dynamix.health import MODEL_FAMILIES, build_health_report, serialize_health_report

    report = build_health_report()
    st.header("Health")
    st.metric("Overall health", report["status"])
    st.metric("Forecast capability", report["forecast_capability"])
    st.caption("Shallow diagnostics check dependencies and draw data. Run dynamix-health --deep for a synthetic forecast.")
    st.metric("Draw data", report["data"]["status"])
    for family in MODEL_FAMILIES:
        entry = report["optional"][family]
        st.metric(family, entry["status"])
        if entry.get("next_step"):
            st.caption(entry["next_step"])
    device = report["device"]
    label = "CPU (CUDA unavailable)" if device["status"] == "unavailable" else "CUDA unverified"
    st.metric("GPU / CPU", device.get("device", label))
    st.caption(report["device"]["reason"])
    st.metric("MILP", report["optional"]["MILP"]["status"])
    st.metric("Output", report["output"]["status"])
    st.download_button("Download health JSON", data=serialize_health_report(report),
                       file_name="dynamix-health.json", mime="application/json")


def _data_file() -> Path:
    from dynamix import constants as C

    return Path(C.DATA_FILE)


def page_data(status: "project_state.ProjectStatus") -> None:
    st.header("1. Data")
    data_file = _data_file()
    st.caption(f"File: `{data_file}`")

    flash = st.session_state.pop("data_flash", None)
    if flash:
        st.success(flash)

    header, rows, err = data_io.read_data(data_file)
    if err:
        st.warning(err)

    st.subheader("Your draws")
    if rows:
        cols = header or data_io.expected_header()
        df = pd.DataFrame(rows, columns=cols[: len(rows[0])])
        st.dataframe(df.iloc[::-1], width="stretch", hide_index=True)  # newest first
        st.caption(f"{len(rows)} draws. Newest at the top.")
    else:
        st.info("No draws yet. Add your first one below.")

    st.subheader("Add a new draw")
    st.caption("New draws come twice a week. Add each one as it happens.")
    ts_cols = (header or data_io.expected_header())[1:]
    with st.form("add_draw", clear_on_submit=True):
        date = st.text_input("Date (dd/mm/yyyy)", placeholder="31/12/2026", key="new_date")
        input_cols = st.columns(len(ts_cols))
        values = [
            input_cols[i].number_input(c, step=1, value=0, format="%d", key=f"new_{c}")
            for i, c in enumerate(ts_cols)
        ]
        submitted = st.form_submit_button("Add draw")

    if submitted:
        res = data_io.append_draw(data_file, date, [int(v) for v in values])
        if res.ok:
            st.session_state["data_flash"] = f"Added draw for {res.date}. It is now the newest row."
            st.rerun()
        else:
            st.error(res.error)


def _log_dir() -> Path:
    from dynamix import constants as C

    return Path(C.OUTPUT_LOGS_DIR)


def _job_progress_display(
    progress: tuple[int, int] | None, eta: str | None, *, folds: bool,
) -> tuple[float, str]:
    if not progress or progress[1] <= 0:
        return 0.0, "Working… (starting up)"
    current, total = progress
    fraction = min(current / total, 1.0)
    unit = "folds completed" if folds else "step"
    label = f"{int(fraction * 100)}%  ·  {unit} {current}/{total}"
    if eta and not folds:
        label += f"  ·  eta {eta}"
    return fraction, label


def render_job_panel(
    *,
    key: str,
    start_label: str,
    action: str,
    options: Optional[Dict[str, object]] = None,
    on_success: Optional[Callable[[], None]] = None,
    confirm_text: Optional[str] = None,
) -> None:
    """Reusable live-job panel (G4.2): start a wrapped CLI, stream its log, show progress, Stop.

    Thin view over ``runner.job_view`` (the state machine lives there, unit-tested). Auto-refreshes
    via a Streamlit fragment while the job runs; shows a success/stopped/failed banner when it ends.
    """
    ss = st.session_state
    jkey = f"job_{key}"
    start_error_key = f"start_error_{key}"
    stop_request_key = f"stop_request_{key}"
    windows = os.name == "nt"

    if jkey not in ss:
        proceed = True
        if confirm_text:
            proceed = st.checkbox(confirm_text, key=f"confirm_{key}")
        if st.button(start_label, key=f"start_{key}", type="primary", disabled=not proceed):
            log_path = _log_dir() / f"gui_{action}_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.log"
            try:
                with st.spinner("Starting the run..."):
                    ss[jkey] = runner.start_job(runner.build_command(action, options or {}), log_path)
            except OSError as exc:
                ss[start_error_key] = str(exc)
            else:
                ss.pop(start_error_key, None)
                ss.pop(f"stopped_{key}", None)
                st.rerun()
        if start_error_key in ss:
            st.error(f"Could not start this run. {ss[start_error_key]}")
        return

    job = ss[jkey]

    def _request_stop() -> None:
        if windows:
            with st.spinner("Stop requested. Waiting for the Windows workers to exit..."):
                runner.stop_job(job)
        else:
            runner.stop_job(job)
            ss[f"stopped_{key}"] = True
        st.rerun()

    def _queue_windows_stop() -> None:
        ss[stop_request_key] = job

    def _body(in_fragment: bool) -> None:
        # Streamlit processes widget callbacks before the next render. Consume a Stop
        # click even if the job finished after the button was drawn.
        if windows and ss.pop(stop_request_key, None) is job:
            _request_stop()
        view = runner.job_view(job, stopped=bool(ss.get(f"stopped_{key}")))
        state, prog, text = view["state"], view["progress"], view["text"]

        if windows and state in {"running", "stop_unconfirmed"}:
            st.caption("Closing this tab leaves the run active. Shut down the GUI server to stop its Windows jobs.")
        if state == "stop_unconfirmed":
            st.error(
                "Windows did not confirm that all workers stopped. "
                f"The run may be unable to start more workers. {view['stop_error']}"
            )
            st.button("Retry Stop", key=f"retry_stop_{key}", on_click=_queue_windows_stop)
        elif state == "running":
            if view["lifecycle_error"]:
                st.error(f"Could not check the Windows job. {view['lifecycle_error']}")
            frac, label = _job_progress_display(prog, view["eta"], folds="walk-forward" in job.cmd)
            st.progress(frac, text=label)
            if windows:
                st.button("Stop", key=f"stop_{key}", on_click=_queue_windows_stop)
            elif st.button("Stop", key=f"stop_{key}"):
                _request_stop()
        elif state == "stopped":
            st.warning("Stopped. All owned Windows workers have exited." if windows else "Stopped.")
        elif view["stop_status"] == "already_finished":
            if view["returncode"] == 0:
                st.info("This run had already finished when Stop was pressed.")
            else:
                st.error(f"This run had already failed (exit code {view['returncode']}). See the log below.")
        elif state == "done":
            st.success("Done.")
            if on_success:
                on_success()
        else:
            st.error(f"Failed (exit code {view['returncode']}). See the log below.")

        st.code(text or "(waiting for output…)", language="log")

        if state in {"stopped", "done", "failed"} and st.button("Clear output", key=f"clear_{key}"):
            ss.pop(jkey, None)
            ss.pop(f"stopped_{key}", None)
            st.rerun()

        if in_fragment and view["returncode"] is not None:
            st.rerun()  # break out of the live fragment to a static render

    if runner.is_running(job):
        st.fragment(lambda: _body(True), run_every=1.5)()
    else:
        _body(False)


def page_train(status: "project_state.ProjectStatus") -> None:
    st.header("2. Train")
    st.write(
        "Train once in a while (Step 2). After each new draw, add it to the notes (Step 5a). "
        "A full training is slow; the incremental update is fast."
    )

    with st.expander("Advanced settings"):
        dedupe = st.checkbox(
            "Store notes in the smaller de-duped form (`--statgrid-dedupe`)", key="train_dedupe"
        )
        resume = st.text_input(
            "Resume from (blank = default) — `--resume`", key="train_resume",
            placeholder="latest, a step index, or a path",
        )
    options: Dict[str, object] = {"dedupe": bool(dedupe)}
    if resume.strip():
        options["resume"] = resume.strip()

    st.subheader("Full training (slow)")
    st.caption("Rebuilds the notes from every draw. Do this rarely — e.g. once every six months.")
    render_job_panel(
        key="train_full",
        start_label="Run full training",
        action="train_full",
        options=options,
        confirm_text="I understand this reads every draw and can take a long time.",
    )

    st.divider()
    st.subheader("Add new draw to notes (fast)")
    st.caption("Folds the newest draw into the training notes (Step 5a).")
    render_job_panel(
        key="train_inc",
        start_label="Add new draw to notes",
        action="train_incremental",
        options=options,
    )


def _render_latest_tickets() -> None:
    status = project_state.read_project_status()
    if not status.forecast_path:
        st.info("No forecast file found yet.")
        return
    view = forecast_results.load_forecast(status.forecast_path)
    if not view.ok:
        st.error(view.error)
        return
    if view.omitted_tickets:
        st.warning(f"Omitted {view.omitted_tickets} ticket(s) with missing or invalid standard lottery balls.")
    if not view.tickets:
        if view.omitted_tickets:
            return
        st.info("The forecast produced no tickets — the models may not be installed (see Home).")
        return

    st.subheader("Your tickets")
    df = pd.DataFrame(view.ticket_rows())
    st.dataframe(df, width="stretch", hide_index=True)

    meta = f"From training run `{view.grid_run_id or '?'}`"
    if view.generated_at:
        meta += f" · generated {view.generated_at}"
    if view.q_any is not None:
        meta += f" · q_any = {view.q_any:.4f}"
    st.caption(meta)
    st.download_button(
        "Download tickets (CSV)", df.to_csv(index=False), file_name="tickets.csv", mime="text/csv"
    )


def page_forecast(status: "project_state.ProjectStatus") -> None:
    st.header("3. Forecast")
    st.write("Make up to 5 tickets for the next draw (Steps 3 and 5b).")
    st.caption("Forecast uses the configured portfolio. Use Optimize & Score to evaluate strategies across historical folds.")

    if not status.has_training:
        st.warning(
            "No training yet. Do a **full training** on the Train page first (Step 2), "
            "then come back here."
        )
        return

    with st.expander("Advanced settings"):
        run_id = st.text_input("Which training run — `--run-id`", value="latest", key="fc_run_id")
        max_tickets = st.number_input(
            "How many tickets — `--max-tickets`", min_value=1, max_value=5, value=5, step=1, key="fc_max",
            help="When attaching to an optimize run, select its ticket count."
        )
        seed = st.number_input("Random seed — `--seed`", value=123, step=1, key="fc_seed")
    options: Dict[str, object] = {
        "run_id": (run_id or "").strip() or "latest",
        "max_tickets": int(max_tickets),
        "seed": int(seed),
    }

    render_job_panel(
        key="forecast",
        start_label="Make tickets",
        action="forecast",
        options=options,
        on_success=_render_latest_tickets,
    )


def _render_latest_scoreboard(*, saved: bool = False) -> None:
    path = optimize_results.latest_summary()
    if not path:
        st.info("No optimize summary found yet.")
        return
    view = optimize_results.load_summary(path)
    if not view.ok:
        st.error(view.error)
        return
    rows = view.scoreboard_rows()
    if not rows:
        st.info("The summary has no scoreboard yet.")
        return

    if "selection_policy" in view.raw:
        st.subheader("Scoreboard (measured on EVAL)")
    else:
        st.subheader("Legacy scoreboard")
        st.caption("Historical selection used realized candidate errors. Rerun optimize to measure prospective performance.")
    if saved:
        st.caption("Latest saved optimizer scoreboard.")
    if view.raw.get("cross_fold_status") == "single_split":
        st.caption("A single split supplies one evaluation window. Cross-fold recommendations require walk-forward evaluation.")
    elif "cross_fold_status" not in view.raw:
        st.caption("This scoreboard predates cross-fold recommendations.")
    df = pd.DataFrame(rows)
    st.caption(view.detector_caption())
    st.caption(view.permutation_status)
    st.dataframe(df, width="stretch", hide_index=True)
    for row in rows:
        label = f"{row['Optimizer']} · {row['verdict']}"
        if hasattr(st, "badge"):
            st.badge(label)
        else:
            st.markdown(f"**{label}**")
    labels = {row["verdict"] for row in rows if row.get("role") != "descriptive_control"}
    if "ROBUST_EDGE" in labels:
        st.success("At least one optimizer has a ROBUST_EDGE verdict on EVAL.")
    elif "WEAK_EDGE" in labels:
        st.info("The strongest verdict on this run is WEAK_EDGE.")
    elif labels == {"NO_EDGE"}:
        st.warning("The intervals provide no evidence of a positive edge on this run.")
    else:
        st.info("Evidence for a positive edge is uncertain or unavailable.")
    st.caption(
        "Net and edge intervals are total EUR. Realized hit rates range from 0 to 1, "
        "and baseline percentile from 0 to 100. Intervals describe past EVAL draws. "
        "A strategy can beat that control and still lose money. Blank values are unavailable. "
        f"Run `{view.grid_run_id or '?'}` · generated {view.generated_at or ''}."
    )
    settings = view.raw.get("uncertainty_settings")
    if isinstance(settings, dict) and settings.get("control_seed") is not None:
        method = ("Paired by EVAL draw" if view.raw.get("comparator_version")
                  else "Historical simulated draws and fixed control total")
        st.caption(f"{method}, seed-{settings['control_seed']} random control. "
                   "The baseline percentile compares across seeds. Short histories can miss rare prizes, "
                   "and identical losses can give a zero-width interval.")
    st.download_button(
        "Download scoreboard (CSV)", df.to_csv(index=False), file_name="scoreboard.csv", mime="text/csv"
    )

    # --- Charts (V4.2) ---
    if "edge_eur" in df.columns and not df.empty:
        st.subheader("Edge per optimizer (EUR)")
        st.caption("Bars above zero beat the random control.")
        st.bar_chart(df.set_index("Optimizer")[["edge_eur"]])

    cal = charts_data.load_calibration(charts_data.latest_calibration())
    if not cal.empty and "optimizer" in cal.columns:
        st.subheader("Reliability (calibration)")
        opts = sorted(cal["optimizer"].astype(str).unique().tolist())
        sel = st.selectbox("Optimizer", opts, key="cal_opt")
        hs = sorted(
            pd.to_numeric(cal.loc[cal["optimizer"].astype(str) == sel, "hit_threshold"], errors="coerce")
            .dropna().unique().tolist()
        )
        curve = charts_data.reliability_curve(cal, optimizer=sel, hit_threshold=int(hs[0]) if hs else None)
        if not curve.empty:
            plot = curve.rename(columns={"empirical": "observed"})
            plot["perfect"] = plot["avg_p"]
            st.line_chart(plot, x="avg_p", y=["observed", "perfect"])
            st.caption("A well-calibrated model sits near the 'perfect' line.")
        st.download_button(
            "Download calibration (CSV)", cal.to_csv(index=False), file_name="calibration.csv", mime="text/csv"
        )


    _render_seed_sensitivity(view.raw)


def _render_seed_sensitivity(report: dict) -> None:
    check = report.get("seed_sensitivity")
    if not check or not check.get("requested_count"):
        return
    st.subheader("Strategy seed sensitivity")
    st.caption(f"Variation in historical net EUR per draw across strategy seeds. "
               f"The advisory cutoff is a population SD above €{check['threshold_sd_eur_per_draw']:g} per draw.")
    for strategy, measured in check["strategies"].items():
        st.write(f"{strategy} · {measured['status']}")
        if measured["status"] == "not_applicable":
            continue
        st.caption(f"{measured['completed_count']}/{check['requested_count']} complete seeds.")
        if measured["sd_eur_per_draw"] is not None:
            st.write(f"Population SD €{measured['sd_eur_per_draw']:.6g}/draw; "
                     f"total-net population variance {measured['variance_eur2']:.6g} EUR².")
        if measured.get("reason"):
            st.caption(measured["reason"])
        if measured["eligibility_flipped"] is None:
            st.caption("Cross-fold eligibility comparison unavailable.")
        else:
            outcome = "changed" if measured["eligibility_flipped"] else "stayed the same"
            st.write(f"Eligibility {outcome} across seeds.")
            for name, seeds in measured["gate_flips"].items():
                if seeds:
                    st.caption(f"{name} changed at seeds {', '.join(map(str, seeds))}.")
        observations = []
        for sample in measured["observations"]:
            row = {key: sample[key] for key in ("seed", "net_eur", "net_eur_per_draw", "eligible")}
            row.update(sample.get("gates") or {})
            reasons = [f"Fold {fold['fold']} · {fold['reason']}" for fold in sample["folds"] if fold.get("reason")]
            if sample.get("reason"):
                reasons.append(sample["reason"])
            if reasons:
                row["unavailable_reason"] = " / ".join(reasons)
            observations.append(row)
        st.dataframe(pd.DataFrame(observations), hide_index=True)


def _render_walkforward(path: Path) -> None:
    import altair as alt
    import json

    st.subheader("Walk-forward evaluation")
    st.caption("Latest saved walk-forward report.")
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
        csv_bytes = path.with_suffix(".csv").read_bytes()
        rows = pd.DataFrame(report["rows"])
        aggregate = pd.DataFrame(report["aggregates"])
    except (OSError, KeyError, ValueError) as exc:
        st.warning(f"Could not read walk-forward results: {exc}")
        return
    st.caption(report.get("comparator_version", "Historical simulated-draw control; edges use the earlier reference."))
    evaluation = report.get("strategy_evaluation")
    if evaluation is None:
        st.info("This walk-forward report predates strategy recommendations.")
    else:
        leaders = evaluation["recommended_strategies"]
        if not leaders:
            st.info(f"No strategy recommended. {evaluation['reason']}")
        elif len(leaders) > 1:
            st.success(f"Tied historical recommendations: {', '.join(leaders)}. {evaluation['reason']}")
        else:
            st.success(f"Recommended historical strategy: {leaders[0]}. {evaluation['reason']}")
        st.caption(f"Compared {len(evaluation['candidates'])} historical strategies. A recommended strategy can lose money. "
                   "Forecast uses its own configured portfolio.")
        for candidate in evaluation["candidates"]:
            score = candidate["score"]
            displayed = "unavailable" if score is None else f"{score:.6g}"
            st.write(f"{candidate['strategy']} · stability {displayed} · "
                     f"{candidate['positive_votes']}/{candidate['planned_folds']} positive folds")
            for gate in candidate["gates"].values():
                st.caption(gate["reason"])
    st.dataframe(aggregate, hide_index=True)
    chart = alt.Chart(rows).mark_point(size=70).encode(
        x=alt.X("fold:O", title="Fold"),
        y=alt.Y("edge_eur:Q", title="Edge (total EUR)"),
        color=alt.Color("strategy:N", title="Strategy"),
        tooltip=["fold:O", "strategy:N", "edge_eur:Q", "verdict:N"],
    )
    st.altair_chart(chart)
    st.dataframe(rows, hide_index=True)
    st.download_button("Download fold results (CSV)", csv_bytes, file_name=path.with_suffix(".csv").name,
                       mime="text/csv")
    _render_seed_sensitivity(report)


def page_optimize(status: "project_state.ProjectStatus") -> None:
    st.header("4. Optimize & Score")
    st.write(
        "Check whether the strategy actually beats a fair random control — the honest verdict. "
        "This runs on your past draws; it does not make new tickets."
    )
    if not status.has_training:
        report = optimize_results.latest_walkforward()
        if report:
            _render_walkforward(report)
        st.warning("No training yet. Do a **full training** on the Train page first (Step 2).")
        return

    with st.expander("Advanced settings"):
        optimizer = st.selectbox(
            "Which optimizer(s) — `--optimizer`", ["all", "greedy", "milp", "bandit", "evo"],
            index=0, key="opt_optimizer",
        )
        seed = st.number_input("Random seed — `--seed`", value=123, step=1, key="opt_seed")
        max_tickets = st.number_input("Tickets per draw", min_value=1, max_value=5, value=5,
                                      step=1, key="opt_max_tickets")
        validation = st.selectbox("Evaluation", ["single-split", "walk-forward"])
        windows = {}
        if st.checkbox("Check strategy seed sensitivity"):
            windows["seed_check"] = st.number_input("Total strategy seeds (including primary)", min_value=2,
                                                    max_value=32, value=2)
        if validation == "walk-forward":
            windows["fold_train_size"] = st.number_input("Training draws per fold", min_value=1, value=20)
            windows["fold_eval_size"] = st.number_input("Evaluation draws per fold", min_value=1, value=5)
    if optimizer == "evo":
        st.info("`evo` is a real but expensive search (opt-in). It can take a while.")
    options: Dict[str, object] = {"run_id": "latest", "optimizer": optimizer, "seed": int(seed),
                                  "validation": validation, "max_tickets": int(max_tickets), **windows}

    active_job = st.session_state.get("job_optimize")
    render_job_panel(
        key="optimize",
        start_label="Run optimize",
        action="optimize",
        options=options,
        on_success=_render_latest_scoreboard if (
            active_job is not None and "walk-forward" not in active_job.cmd
        ) else None,
    )
    if "job_optimize" not in st.session_state and optimize_results.latest_summary():
        _render_latest_scoreboard(saved=True)
    report = optimize_results.latest_walkforward()
    if report:
        _render_walkforward(report)


def page_single(status: "project_state.ProjectStatus") -> None:
    st.header("Quick single-series")
    st.write("A fast peek at one series' next values. No training needed — it runs the models directly.")

    if not status.models_installed:
        st.warning(
            "The forecasting models are not installed, so results will show **N/A**. "
            "Install them with `pip install -e .[models]`."
        )

    ts_cols = data_io.expected_header()[1:]  # TS_1..TS_7
    c1, c2 = st.columns(2)
    target = c1.selectbox("Series — `--target`", ["All series"] + ts_cols, index=0, key="ss_target")
    horizon = c2.number_input(
        "Steps ahead — `--horizon`", min_value=1, max_value=50, value=5, step=1, key="ss_horizon"
    )

    with st.expander("Advanced settings"):
        no_window = st.checkbox("Use the full history — `--no-window`", key="ss_no_window")
        window = st.number_input(
            "Training window in rounds — `--window` (0 = default)", min_value=0, value=0, step=1, key="ss_window"
        )

    options: Dict[str, object] = {"horizon": int(horizon)}
    if target != "All series":
        options["target"] = target
    if no_window:
        options["no_window"] = True
    elif int(window) > 0:
        options["window"] = int(window)

    render_job_panel(key="single", start_label="Run", action="single_series", options=options)


def _render_latest_report() -> None:
    path = report_io.latest_report()
    text = report_io.read_report(path)
    if not text:
        st.info("No report file found yet.")
        return
    st.subheader("Report")
    for line in text.splitlines():
        if line.startswith(WARNING_PREFIX):
            st.warning(line)
    st.code(text, language="text")
    st.download_button(
        "Download report (.txt)", text, file_name=path.name if path else "report.txt", mime="text/plain"
    )


def _render_fairness():
    import json
    import os
    from dynamix.fairness import ASSUMPTION, analyze, matches_report

    st.subheader("Draw fairness")
    st.caption(ASSUMPTION + " These tests measure marginal frequencies. They cannot "
               "establish independence over time or forecast performance.")
    source = Path(st.text_input("Draw CSV",
                                value=os.environ.get("DYNAMIX_DATA_FILE") or str(_data_file())))
    attachment = st.file_uploader("Verify a saved fairness report (optional)", type="json")
    if not st.checkbox("Analyze these draws under the stated rules", key="fairness_requested"):
        return
    verified = st.checkbox("I confirm the draw dates are correct. Include star results.", key="fairness_dates")
    try:
        # A changed file changes the cache key even when its path stays the same.
        report = st.cache_data(show_spinner=False, max_entries=4)(analyze)(
            source.read_bytes(), source.name, verified_star_dates=verified)
        if attachment and not matches_report(json.loads(attachment.getvalue()), report):
            st.error("Saved report does not match these draws and analysis settings.")
            return
    except (ValueError, OSError) as exc:
        st.error(f"Fairness report unavailable: {exc}")
        return
    st.write(report["conclusion"])
    for row in report["tests"]:
        if row["target"] == "TS_6" and row["p_raw"] is None:
            st.caption(f"Stars {row['era']}: {row['conclusion']}.")
    st.caption(f"{report['input_name']} · {report['draws']} draws · {report['first_date']} "
               f"through {report['last_date']} · SHA-256 {report['sha256']}")
    st.caption(f"{report['correction']}, α = {report['alpha']}. Positional simulation uses "
               f"{report['replicates']} replicates, resolution {report['resolution']}, "
               f"seed {report['seed']}. Runtime {report['runtime_seconds']:.2f} s.")
    positions = [r for r in report["tests"] if r["kind"] == "position"]
    p_format = {key: st.column_config.NumberColumn(format="%.5e") for key in ("p_raw", "p_adjusted")}
    st.dataframe(pd.DataFrame([{k: r[k] for k in ("era", "target", "statistic", "p_raw", "p_adjusted",
                                                   "method", "conclusion")} for r in positions]),
                 column_config=p_format)
    available = {f"{r['target']} ({r['era']})": r for r in positions if r["observed"] is not None}
    pos = available[st.selectbox("Position frequencies", list(available))]
    st.dataframe(pd.DataFrame(dict(ball=range(1, len(pos["observed"]) + 1),
                                   observed=pos["observed"], expected=pos["expected"])))
    st.dataframe(pd.DataFrame([r for r in report["tests"] if r["kind"] == "ball"]),
                 column_config=p_format)
    st.download_button("Download fairness report", json.dumps(report, indent=2),
                       file_name="fairness.json", mime="application/json")


def page_reports(status: "project_state.ProjectStatus") -> None:
    st.header("Reports")
    from dynamix.webapp.trend_page import render_runtime_trends

    latest = _render_audits(show_location_note=True)
    render_runtime_trends(runner._repo_root(), latest)
    _render_fairness()
    st.write(
        "Make a readable report from a training checkpoint: how often it hit, and the near-misses."
    )
    if not status.has_training:
        st.warning("No training yet. Do a **full training** on the Train page first (Step 2).")
        return

    checkpoint = st.text_input("Checkpoint — `--checkpoint`", value="latest", key="rep_ckpt")
    with st.expander("Advanced settings"):
        show_multihit = st.checkbox("Show every near-miss — `--show-multihit`", key="rep_multi")
        max_per_hit = st.number_input(
            "Limit rows per win level — `--max-per-hit` (0 = all)", min_value=0, value=0, step=1, key="rep_max"
        )
    options: Dict[str, object] = {"checkpoint": (checkpoint or "").strip() or "latest"}
    if show_multihit:
        options["show_multihit"] = True
    if int(max_per_hit) > 0:
        options["max_per_hit"] = int(max_per_hit)

    render_job_panel(
        key="report",
        start_label="Generate report",
        action="report",
        options=options,
        on_success=_render_latest_report,
    )


def _draw_history_insights(reports: Path) -> None:
    import hashlib
    from dynamix import insights_report

    st.subheader("Your numbers against the exact odds")
    path = Path(st.text_input("Draw CSV path", value=str(_data_file())))
    snapshot = st.session_state.get("insights_draw_snapshot")
    selected = snapshot is not None and snapshot[0] == path
    if st.button("Reload draw CSV" if selected else "Load draw CSV"):
        try:
            data = path.read_bytes()
        except OSError:
            st.warning("The selected draw CSV could not be read.")
            return
        snapshot = path, data, hashlib.sha256(data).hexdigest()
        st.session_state.insights_draw_snapshot = snapshot
        selected = True
    if not selected:
        return
    _, data, digest = snapshot
    st.text(f"Draw CSV {path.name} · SHA-256 {digest}")
    confirmed = st.checkbox("I verified the dates in this draw CSV", key=f"insights_draw_dates_{digest}")
    try:
        load = st.cache_data(show_spinner=False, max_entries=4)(insights_report.read_draw_history)
        run = load(path, data, verified_star_dates=confirmed)
    except ValueError as exc:
        st.warning(str(exc))
        return
    st.text(run.input_status())
    _render_insights_report(run, reports)


def page_insights() -> None:
    from dynamix import constants, insights_report, viz

    st.header("Insights")
    reports = Path(constants.OUTPUT_REPORTS_DIR)
    grid_root = reports / "Exports" / "StatGrid"
    grids = sorted(p.name for p in grid_root.glob("*") if p.is_dir())
    sources = ["Saved summary", "StatGrid", "Draw CSV"] if grids else ["Saved summary", "Draw CSV"]
    source = st.radio("Evidence source", sources, horizontal=True)
    if source == "Draw CSV":
        _draw_history_insights(reports)
        return
    if source == "StatGrid":
        name = st.selectbox("StatGrid run", grids, index=None, placeholder="Select a grid to load")
        if not name:
            return
        try:
            run = st.session_state.get("insights_grid_snapshot")
            reload_grid = st.button("Reload selected grid")
            if run is None or run.source != name or reload_grid:
                st.session_state.pop("insights_grid_snapshot", None)
                run = insights_report.read_grid(reports, name)
                st.session_state.insights_grid_snapshot = run
        except (OSError, ValueError, TypeError, KeyError) as exc:
            st.warning(f"StatGrid unavailable: {exc}")
            return
        st.text(f"{run.label} · Evidence SHA-256 {run.digest}")
    else:
        runs, problems = insights_report.discover(reports)
        for problem in problems:
            st.caption(problem)
        previous = st.session_state.get("insights_snapshot")
        if previous is not None:
            runs.setdefault(previous.digest, previous)
        if not runs:
            st.info("No saved optimizer summaries are available.")
            return
        options = sorted(runs, key=lambda key: (runs[key].saved_time, key), reverse=True)
        selected = st.selectbox("Saved run", options, format_func=lambda key: runs[key].label,
                                index=options.index(previous.digest) if previous else 0,
                                key="insights_selected")
        run = runs[selected]
        refresh = run.summary.get("permutation_experiment_identity") and st.button("Reload Luck check")
        if previous is not None and previous.digest == run.digest and previous.permutation is not None and not refresh:
            run = previous
        else:
            run = insights_report.attach_permutation(run, reports / "Optimization")
        st.session_state.insights_snapshot = run
        st.text(f"Summary SHA-256 {run.digest}")
        provenance = run.control_provenance()
        if provenance:
            st.text(provenance)
    st.text(run.input_status())
    window = st.text_input("Timeline window (events)", str(viz.DEFAULT_WINDOW))
    position = st.selectbox("Timeline and rounding position", (viz.ALL_POSITIONS, *viz.POSITIONS))
    era = insights_report.ALL_ERAS
    confirmed = False
    if "rounding_comparison" in run.summary:
        era = st.selectbox("Rounding comparison date filter", (era, *insights_report.ERAS))
        confirmed = st.checkbox("I verified the saved draw dates for this run", key=f"rounding_dates_{run.digest}")
    try:
        settings = insights_report.TimelineSettings(int(window), position, era, confirmed)
    except ValueError:
        st.warning("Enter a positive whole number of events for the timeline window.")
        return
    _render_insights_report(run, reports, settings)


def _render_insights_report(run, reports, settings=None) -> None:
    from dynamix import insights_report, viz

    settings = settings if settings is not None else insights_report.TimelineSettings()
    sections = insights_report.prepare_run(run, settings)
    if not sections:
        st.info(insights_report.EMPTY)
    for section_index, section in enumerate(sections):
        if isinstance(section, viz.Section) and section.guide:
            st.subheader(f"[{section.title}]({section.guide})")
        else:
            st.subheader(section.title)
        if isinstance(section, viz.Unavailable):
            st.info(section.reason)
            continue
        st.text(section.evidence)
        chart, values = st.columns([3, 2])
        try:
            table = section.display_table()
            chart.plotly_chart(section.figure, key=f"insights_chart_{section_index}")
            values.dataframe(table, hide_index=True)
        except (AttributeError, ValueError, TypeError, ArithmeticError):
            st.info("Saved values could not be displayed.")
    if st.button("Generate offline report"):
        try:
            path = insights_report.write_report(run, sections, reports, settings)
        except OSError as exc:
            st.error(f"Could not write the report ({type(exc).__name__}).")
        else:
            st.success(f"Saved to {path}")


PAGES = {
    "Home": page_home,
    "1. Data": page_data,
    "2. Train": page_train,
    "3. Forecast": page_forecast,
    "4. Optimize": page_optimize,
    "Reports": page_reports,
    "Single series": page_single,
}


def main() -> None:
    st.set_page_config(page_title=APP_TITLE, page_icon="🎯", layout="wide")
    st.title(APP_TITLE)

    st.sidebar.title("Steps")
    choice = st.sidebar.radio("Go to", [*PAGES, "Insights", "Health"], label_visibility="collapsed")
    st.sidebar.divider()
    if choice == "Insights":
        page_insights()
    elif choice == "Health":
        page_health()
    else:
        status = project_state.read_project_status()
        _render_status(status)
        PAGES[choice](status)

    st.divider()
    st.caption(
        "Same workflow as the User manual — just click instead of typing. "
        "The command-line steps still work exactly as before."
    )


if __name__ == "__main__":
    main()
