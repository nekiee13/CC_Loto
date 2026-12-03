# E5 data integrity review — B-20261115-1345

Status: **Partial**. After G3 approval, nine invented transformation cases ran from `synthetic_runtime.py` in an isolated external temp environment; all nine matched their hand-derived code-behavior predictions (`../evidence/E7_runtime_results.md`). No real product data or golden fixture content was copied into audit evidence. The nine matches do not establish domain correctness. Other examples remain static only.

## D-07 data paths

```mermaid
flowchart LR
  CSV[CSV input] --> Read[data_utils.load_lottery_data]
  Read --> Date[parse date; sort; duplicate policy]
  Date --> TS[select TS_1..TS_7]
  TS --> Numeric[numeric coercion; missing-row policy; float32]
  Numeric --> CLI[CLI/model forecast]
  Numeric --> Stat[stat backtest]
  Stat --> Grid[StatGrid CSV parts]
  Grid --> Load[opt_data.load_statgrid_run; coercion]
  Load --> Slice[resolve_slices]
  Slice --> Optimize[optimizer state/report]
  Slice --> Forecast[ticket forecast JSON]
  Stat --> CP[checkpoint pickle]
  CP --> Report[stat_report text report]
```

The Streamlit and Tk workflows select or launch these paths and add job logs (`webapp/runner.py:96-130`); their data effects are inherited from the child path. Detailed per-column candidate-grid transformations and model internals remain open.

## Boundary contracts

| Boundary | Inferred format and range | Validation in current code | Ref |
|---|---|---|---|
| CSV → loader | Configured separator/UTF-8-SIG, `Date` as `%d/%m/%Y`, `TS_1`..`TS_7`; at least 200 retained rows by default | Partly: read errors wrapped, dates coerced, missing columns rejected, numeric invalid values dropped; numeric lottery range and duplicate TS values not checked here | `constants.py:94-97`, `:143`, `:244-245`; `data_utils.py:323-346`, `:280-288` |
| loader → model | `(float32[n,7], DatetimeIndex[n], DataFrame[n,7])`; optional event ID in DataFrame only | Partly: length and all-NaN checks; event mode preserves duplicate dates | `data_utils.py:155-214`, `:241-277`, `:348-387` |
| model → CLI | Prediction frame with target or `PCE_Pred`, first step converted to displayed ball | Partly: exception becomes N/A; detailed value/range behavior pending | `run_cli.py:191-244` |
| stat → StatGrid | CSV parts with required candidate and truth columns, schema/manifest | Partly: exporter schema written and checkpointed; exhaustive field validation pending | `stat.py:335-464`, `:976-1010` |
| StatGrid → optimizer | Nonempty grid, `REQUIRED_COLS`, numeric identifiers/truth/hits and model names | Partly: required columns checked; invalid numeric integer fields become zero | `opt/opt_data.py:76-143` |
| checkpoint → report | Pickled state with stats and distribution fields | Partly: missing fields become defaults; arbitrary pickle object may execute during load | `stat.py:651-662`; `stat_report.py:303-350` |

All contracts above are **Inferred** from code unless a source line explicitly checks them. Real-data shape and value ranges remain Unknown.

## Transformation checklist and candidate deviations

| Step | Off-by-one / rounding / type / units / date / encoding / missing / duplicates / order / truncation / decimal / mutation review |
|---|---|
| Date parse (`data_utils.py:155-214`) | Explicit date format, invalid dates coerced to NaT then rows dropped **without count log** (`:175-188`); valid dates sorted; calendar mode keeps last duplicate, event mode keeps all. No timezone conversion. Inferred row-loss candidate **F-005**: 3 invented rows, one malformed date, yields 2 without a dropped-row warning. |
| Numeric alignment (`data_utils.py:241-277`) | Non-numeric → NaN; all-NaN rows removed before drop count; event mode then removes any remaining NaN and warns only about that second set. Converts retained numbers to float32, potentially losing decimal precision; expected lottery values appear integer-like but range/precision contract is not enforced. Calendar mode inserts frequency rows then forward fills; event mode keeps input event order after date sort. Candidate **F-006**: one all-invalid TS row disappears without inclusion in reported `dropped` count. |
| StatGrid load (`opt/opt_data.py:76-143`) | Concatenates sorted part names; required columns checked; integer columns invalid/NaN → 0 without per-row warning (`:118-123`), including `dataset_index`, `true`, `hit`. All-zero dataset index triggers general warning (`:140-141`); mixed valid/invalid values do not. Candidate **F-007**: invented index values `['12','bad']` become `[12,0]`, potentially changing train/eval grouping. |
| Forecast window (`run_cli.py:153-170`) | `w<=0` means full history; `tail(w)` preserves last w rows; CLI sets mutable module config at `:180-185`. No observed off-by-one in this slice; order dependence possible if same process invokes functions sequentially. |
| Candidate rounding/grid rows (`candidate_grid.py:139-165`, `:273-339`) | Seven modes use `int`, floor/ceil, or `Decimal(str(value))`; HALF_UP/DOWN/EVEN/AWAY distinctions are explicit. `NaN`/infinity become rounded zero (`:139-141`), while a missing/non-integer truth becomes zero (`:294-299`). That can create a false `hit=1` for an invalid prediction/truth pair (`:312-316`). Candidate **F-009**: invented `true='bad'`, prediction `NaN` yields `rounded=0`, `true=0`, `hit=1`; this is a static worked example. Integer truth conversion also truncates decimal input if the loader admitted it. Row generation skips absent/invalid model forecasts without a count (`:300-310`), a record-loss path. No shared input mutation is visible in this function. |

## Edge cases and synthetic cases

Expected behavior below follows the code-defined loader/grid contract unless marked **open expectation**. S01–S09 were checked in E7 with reduced synthetic row counts and `min_history=1`; S10–S11 remain not-run. A full main-workflow matrix (normal plus three edges each) remains open.

The [synthetic workflow case catalogue](synthetic_workflow_cases.md) now records one normal and three edge designs for each W01–W07, with code-derived expected observation, unknown numerical or product-intent oracles, and literal runtime state. Only the nine approved transformation cases have executed; the catalogue does not close end-to-end verification.

| Case | Invented input | Expected by contract / hand derivation | Static prediction | Runtime |
|---|---|---|---|---|
| S01 normal loader | 200 date rows with seven numeric TS columns | 200 retained, float32 shape `(200,7)` | 200 retained if no duplicates | G3/E7 |
| S02 malformed date | 201 rows, one `Date='bad'` | Open expectation: reject or report 1 omitted row | Date coerced, one row dropped without count, 200 remain (`data_utils.py:175-188`) | G3/E7 |
| S03 missing TS column | 200 rows lacking `TS_7` | Explicit error | `ValueError` names missing column (`data_utils.py:229-235`) | G3/E7 |
| S04 duplicate date/event mode | 200 rows, two same dates | 200 events preserved | Duplicate timestamps retained and info logged (`data_utils.py:196-209`) | G3/E7 |
| S05 invalid numeric row | 201 rows, one row has all seven TS values `'x'` | Open expectation: reject or count lost row | Row dropped before drop-count calculation (`data_utils.py:252-267`); 200 remain | G3/E7 |
| S06 grid normal | Two parts, indices 1 and 2, all required columns | Two rows, ordered by part filename then row | Concatenates, coerces, returns two (`opt/opt_data.py:92-143`) | G3/E7 |
| S07 bad grid index | Two rows, `dataset_index` 12 and `'bad'` | Open expectation: reject bad identifier | `12,0` after coercion, with no all-zero warning (`opt/opt_data.py:118-143`) | G3/E7 |
| S08 empty grid | Part header only | Error | `ValueError` (`opt/opt_data.py:109-112`) | G3/E7 |
| S09 missing grid column | Omit `dataset_index` | Error | `ValueError` (`opt/opt_data.py:114-116`) | G3/E7 |
| S10 missing checkpoint | nonexistent path | Error | Report prints error and returns (`stat_report.py:303-308`); exit status may be zero | G3/E7 |
| S11 invalid truth/prediction | `true='bad'`, `pred=NaN` in candidate builder | Open expectation: reject invalid pair, no credited hit | Both map to zero and `hit=1` (`candidate_grid.py:294-316`) | G3/E7 |

Randomness: PCE and Darts use configured seeds (`pce_narx.py:413-419`; `darts_core.py:180-309`); optimizer strategies use `cfg.seed` (`opt/opt_strategies.py:563`, `:780-848`). Time stamps affect run IDs, report names, and metadata (`stat.py:221-231`; `opt/opt_state.py:38`, `:123-133`; `opt/opt_diagnostics.py:83`, `:173`). Numerical repeatability across libraries and hardware is unverified. No approved nonsensitive tabular sample was indexed; test data can be inspected structurally in E7 only after exact path review.
