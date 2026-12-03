# E10 evidence recheck — B-20261115-1345

Method: `python -B docs/audit/working/check_e10_references.py` extracted **102** explicit
`path:line` occurrences (65 unique locations) from the six published documents. Every
location was checked against a current file and line count: exit **0**, zero missing or
out-of-range locations. The deterministic first-occurrence sample chose every third unique
location plus the lock pin: **23 distinct locations**, exceeding 20% of 102 occurrences
when each selected location is counted once (required minimum 21 and no fewer than 15).
I reopened each source region and compared it to the sentence or diagram note that cited it.
The range checks alone would not establish semantic support.

| Reopened location | Claim checked | Result |
|---|---|---|
| `pyproject.toml:5-10` | Package identity and Python floor | Supported |
| `src/dynamix/constants.py:94-118` | Seven positional series and event mode | Supported |
| `src/dynamix/data_utils.py:169-271` | Date and numeric filtering paths | Supported |
| `src/dynamix/entrypoints/orchestrator.py:398-569` | Optimization path and state | Supported |
| `src/dynamix/webapp/launch.py:20-35` | Streamlit subprocess launcher | Supported |
| `pyproject.toml:32-39` | Five console entry points | Supported |
| `src/dynamix/entrypoints/orchestrator.py:382-395` | Forecast JSON write | Supported |
| `src/dynamix/stat.py:335-464` | Candidate grid export class | Supported |
| `src/dynamix/data_utils.py:323-387` | CSV loader and validation stages | Supported |
| `opt/opt_strategies.py:343-350` | Greedy strategy function-level relationship in D-08 | Supported |
| `docs/SRS.md:127-139` | Historical forecast intent and model families | Supported, historical source clearly labeled |
| `pyproject.toml:27-39` | Optional GUI package and entry point | Supported |
| `src/dynamix/dynamix_core.py:37-75` | Optional dependency/import guard | Supported |
| `src/dynamix/dynamix_core.py:210-219` | Two `sys.path.insert` calls (F-011) | Supported; native integration guard reopened |
| `opt/opt_data.py:118-143` | Bad integer becomes zero (F-007) | Supported; approved S07 result also checked |
| `docs/architecture.md:10` | Historical fixed default input wording (F-002) | Supported against current environment override |
| `orchestrator.py:1-16` | Current thin root shim (F-003) | Supported against dated older AS-IS |
| `docs/AS-IS.md:1-4` | Historical snapshot date (rejected F-004) | Supported; not a current test-count claim |
| `README.md:60-64` | Backtest and checkpoint command examples | Supported; manual marks full runs unverified |
| `README.md:68` | Ticket forecast command example | Supported; manual marks full run unverified |
| `src/dynamix/entrypoints/gui.py:543-914` | Tk callbacks and worker | Supported; no interactive execution inferred |
| `opt/opt_config.py:253-291` | Operator optimizer controls | Supported; manual does not claim runtime verification |
| `requirements.lock:10-12` | `pandas==3.0.4` pin (F-010, High) | Supported |

The only High-severity finding is F-010; no Critical finding is recorded. Its lock pin,
the [official PyPI release record](https://pypi.org/project/pandas/3.0.4/), and the
[E7 run record](../evidence/E7_runtime_results.md) were reopened. PyPI marks that
release yanked and gives reported datetime-related segfaults as the reason; no crash was
observed in this audit. The original first-install pip warning was inspected and recorded
in E7, but a repeated run overwrote that log, so the exact first-run log cannot be reopened.
The primary PyPI record independently supports the release-status claim. Notes now cites it
and states the log-provenance limit.

All confirmed finding rows in `Notes.md` have a source or runtime evidence reference.
The architecture narrative cites inventories, source paths, or the validated diagram
sources for its factual claims. No sampled citation was wrong, so the plan's
category-wide recheck trigger was not activated. This sampling result does not certify
every unsampled claim; E2's broader historical-document claim inventory remains partial.
