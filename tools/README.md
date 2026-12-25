# Repository tools

Run the examples from the checkout root unless a row specifies another working directory. Replace uppercase arguments with your own paths or values. **Supported** covers product and support-operator workflows. **Dev-only** covers CI checks, diagnostics and maintenance scripts.

## StatGrid

| Tool | Status | Purpose and invocation |
| --- | --- | --- |
| [statgrid/statgrid_merge.py](statgrid/statgrid_merge.py) | supported | Merge gzip export shards into a deduplicated `db-1.0` database. Install the base package with `python -m pip install -e .`, then run `python tools/statgrid/statgrid_merge.py --statgrid-root GRID_ROOT --db-dir DB_DIR --runs RUN_A RUN_B`. Default mode `replace` rebuilds the destination. Use `--mode append` to read the existing database first, `--latest N` to select the last N run names in sorted order, and `--rows-per-part N` to set the output shard limit. |

The default input and destination are `Output/Reports/Exports/StatGrid` and `Output/Reports/Exports/StatGrid_DB` under the working directory, independently of `DYNAMIX_OUTPUT_DIR`. Even with explicit paths, a merge creates `Output/Reports/Exports/` under the working directory and uses `StatGrid_DB.lock` there. Run merges from the same checkout root so they see the same lock. The tool builds a temporary sibling of the destination and renames directories to publish the result. See the [StatGrid formats and overlap rules](../docs/statgrid_schema.md).

## Support operations

Use the support-operator Python environment with PyYAML and jsonschema. The aggregate also accepts a separate interpreter with the product installed.

| Tool | Status | Purpose and invocation |
| --- | --- | --- |
| [support/agent_coord.py](support/agent_coord.py) | supported | Validate coordination records with `python tools/support/agent_coord.py .`. Add `--write-board` to regenerate `coordination/BOARD.md`. |
| [support/make_handoff.py](support/make_handoff.py) | supported | With `tools/support` on the Python import path, use `from make_handoff import publish` and call `publish(root, record)` with a repository `Path` and a populated `HandoffRecord`. Publication writes the immutable record, updates `HANDOFF.md` and appends to `support/log.md`. The aggregate uses the module to parse and validate an existing handoff. |
| [support/_support_shared.py](support/_support_shared.py) | supported | Imported by `agent_coord.py` and `make_handoff.py` for YAML frontmatter parsing and sensitive-text checks. Invoke it through those callers. |
| [validate_support.py](validate_support.py) | supported | Run `python tools/validate_support.py --root . --native-python PRODUCT_PYTHON --no-record` to check coordination, handoff and schemas and run focused support contract tests. |

## CI and developer tools

| Tool | Status | Purpose and invocation |
| --- | --- | --- |
| [ci/check_complexity.py](ci/check_complexity.py) | dev-only | Run `python tools/ci/check_complexity.py` with Git and CI's pinned Ruff on PATH. Checks tracked Python sources and stubs against the U17 ceiling and per-function caps. |
| [ci/check_docs_freshness.py](ci/check_docs_freshness.py) | dev-only | Run `python tools/ci/check_docs_freshness.py` in a full Git checkout. Posts advisory architecture and SRS freshness notices using the substantive review dates in the [documentation index](../docs/INDEX.md#substantive-reviews). |
| [ci/check_line_coverage.py](ci/check_line_coverage.py) | dev-only | Run `python tools/ci/check_line_coverage.py COVERAGE_JSON --fail-under 62` on the Coverage.py JSON report filtered to the Core source paths. Compares covered lines with total statements. |
| [ci/health_smoke.py](ci/health_smoke.py) | dev-only | Run `python tools/ci/health_smoke.py` with the base package installed. Calls that interpreter's `dynamix-health --json` on disposable synthetic draws and checks the shallow health report. |
| [ci/validate_committed_draws.py](ci/validate_committed_draws.py) | dev-only | From the repository root with Git and the base package, run `python tools/ci/validate_committed_draws.py FULL_COMMIT_SHA`. Checks a temporary copy of the commit's `DATA.csv` with the product loader and reports the result without printing draw values. |
| [ci/verify_test_results.py](ci/verify_test_results.py) | dev-only | Run `python tools/ci/verify_test_results.py windows 3.12 RESULTS_JSON` on the native runner's `--ci-results` report. Pass the tested profile (`windows` or `linux`) and Python major.minor to check default layers and required platform tests. |
| [qa/verify_optconfig_casts.py](qa/verify_optconfig_casts.py) | dev-only | Run `python tools/qa/verify_optconfig_casts.py` to scan checkout tests for direct `OptConfig` casts outside the allowed `tests/_typing.py` adapter. |
| [darts/check_darts_params.py](darts/check_darts_params.py) | dev-only | In an environment with the optional Darts neural models installed (project extra `models`), run `python tools/darts/check_darts_params.py`. It imports `NBEATSModel` at startup and prints its constructor parameters, highlighting trainer parameters. |
| [maintenance/fix_darts_install.py](maintenance/fix_darts_install.py) | dev-only | Obsolete pre-package repair script. Its historical invocation is `python /path/to/checkout/tools/maintenance/fix_darts_install.py` from a legacy directory containing `Darts_Core.py`. It creates a timestamped backup and can overwrite the entire file with embedded code. Use only in that legacy layout. The current product module is `src/dynamix/darts_core.py`. |
