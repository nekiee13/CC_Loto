"""Verify that CI ran the full default suite and its platform witnesses."""

import argparse
import json
from pathlib import Path


# Counts from the first verified hosted Windows run. New tests may exceed these floors.
BASELINE = dict(zip(("core-unit", "contract", "optimization-core", "state-integrity", "integration", "webapp"),
                    (111, 166, 36, 17, 70, 114)))

WINDOWS_WITNESSES = {
    "tests.webapp.test_windows_runner.TestWindowsJobTree": (
        "test_immediate_tree_ignores_console_break_and_preserves_sentinel",
        "test_delayed_descendant",
        "test_parent_exit_leaves_the_tree_stoppable",
        "test_repeated_stop_does_not_affect_a_new_job",
        "test_termination_error_keeps_owned_running_job_and_can_retry",
        "test_denied_stop_followed_by_natural_exit_is_already_finished",
        "test_stop_freezes_admission_before_terminating",
        "test_stop_does_not_capture_a_pid_outside_the_job",
        "test_admission_freeze_preserves_kill_on_close_after_denied_stop",
        "test_zero_accounting_does_not_replace_handle_confirmation",
        "test_launch_and_containment_failures_release_the_log",
        "test_outer_job_limit_fails_safely_before_any_command_runs",
        "test_natural_completion_and_failed_exit",
        "test_natural_tree_completion_is_not_cancellation",
        "test_server_exit_kills_a_tree_after_losing_the_session_reference",
        "test_rapid_stop_cycles_release_handles",
    ),
    "tests.webapp.test_job_stop_page.TestWindowsJobStopPages": (
        "test_optimize_stop_retries_without_success_then_clears_and_restarts",
        "test_training_full_and_incremental_stop_use_the_real_panels",
        "test_natural_completion_racing_stop_has_no_success_callback",
        "test_previous_jobs_queued_stop_cannot_stop_current_job",
        "test_single_split_success_uses_original_validation_when_widget_changes",
        "test_walkforward_success_uses_original_validation_when_widget_changes",
        "test_finished_between_stop_button_render_and_click_is_not_a_success_callback",
        "test_startup_error_is_visible_and_retryable",
        "test_walkforward_stop_does_not_make_saved_report_the_job_result",
    ),
    "tests.state_integrity.test_stop_writers.TestWindowsReplacementWithReader": (
        "test_replace_retries_when_reader_releases_destination",
        "test_replace_times_out_with_previous_bytes_and_cleans_sibling",
    ),
    "tests.state_integrity.test_stop_writers.TestWindowsInterruptedWriters": (
        "test_training_checkpoint_survives_interrupted_same_step_replacement",
        "test_optimizer_current_summary_survives_interrupted_replacement",
        "test_optimizer_historical_summary_survives_interrupted_replacement",
        "test_forecast_report_survives_interrupted_replacement",
        "test_optimizer_resume_pickle_survives_interrupted_replacement",
        "test_optimizer_metadata_survives_after_new_resume_pickle_publishes",
    ),
    "tests.contract.test_insights_report.InsightsReport": (
        "test_browser_renders_offline_and_detects_external_request",
        "test_browser_worker_cleans_descendants_on_exit_error_and_timeout",
    ),
}
POSIX_WITNESS = (
    "tests.webapp.test_posix_runner.TestNativePosixRunner.test_session_sigterm_reaches_the_process_group_only"
)


def verify(report, profile, python_version):
    problems = []
    expected_platform = "win32" if profile == "windows" else "linux"
    if report["platform"] != expected_platform:
        problems.append(f"Expected {expected_platform}, got {report['platform']}.")
    actual_version = ".".join(report["python"].split(maxsplit=1)[0].split(".")[:2])
    if actual_version != python_version:
        problems.append(f"Expected Python {python_version}, got {actual_version}.")
    if report["pattern"] != "test*.py":
        problems.append("The default test pattern is required.")
    if tuple(report["layers"]) != tuple(BASELINE):
        problems.append("All six default layers must run in order.")

    successes = set()
    for layer_name, minimum in BASELINE.items():
        layer = report["layers"].get(layer_name)
        if layer is None:
            continue
        if layer["ran"] < minimum or layer["ran"] != layer["discovered"]:
            problems.append(f"{layer_name} ran {layer['ran']} of {layer['discovered']} tests, minimum {minimum}.")
        ran = set(layer["started"])
        passed, skipped = set(layer["passed"]), set(layer["skips"])
        if len(ran) != layer["ran"] or ran != passed | skipped or passed & skipped:
            problems.append(f"{layer_name} must report one passing or skipped result per test.")
        if layer["errors"] or layer["failures"] or layer["unexpected_successes"]:
            problems.append(f"{layer_name} contains failures or errors.")
        successes.update(passed - skipped)

    required = {POSIX_WITNESS}
    if profile == "windows":
        required = {f"{cls}.{method}" for cls, methods in WINDOWS_WITNESSES.items() for method in methods}
    problems.extend(f"Required witness did not pass: {test}" for test in sorted(required - successes))
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=["windows", "linux"])
    parser.add_argument("python_version")
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        report = json.loads(args.report.read_text(encoding="utf-8"))
        problems = verify(report, args.profile, args.python_version)
        for name, result in report["layers"].items():
            print(f"{name}: {result['ran']} ran, {len(result['skips'])} skipped, "
                  f"{len(result['failures'])} failures, {len(result['errors'])} errors, "
                  f"{result['duration_seconds']} seconds")
            for test, reason in result["skips"].items():
                print(f"  skipped {test}: {reason}")
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        print(f"Test evidence is missing or invalid: {exc}")
        return 1
    for problem in problems:
        print(problem)
    return int(bool(problems))


if __name__ == "__main__":
    raise SystemExit(main())
