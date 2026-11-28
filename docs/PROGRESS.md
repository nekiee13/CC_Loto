# Progress Tracker

Living status board for the work specified in [TDD_PLAN.md](plans/TDD_PLAN.md). Update the **Status**
and **Notes** columns as tasks move; log notable changes in the Progress Log at the bottom.
Full What/Why/TDD steps and acceptance criteria live in `plans/TDD_PLAN.md` (this file is just the
scoreboard).

**Status legend:** ⬜ Todo · 🟡 In progress · 🔵 In review · ✅ Done · ⏸️ Blocked · ❌ Dropped

_Last updated: 2026-07-03 (ALL epics complete — 21/21; + post-plan forecast-domain, progress-bar & Tkinter-GUI fixes; conda install docs)_

---

## Epic summary

| Epic | Priority | Status | Done / Total | Notes |
|------|----------|--------|--------------|-------|
| E1 — Honest EV/ROI + calibration scoreboard | P0 | ✅ Done | 4 / 4 | scoreboard in summary + console verdict |
| E2 — Packaging & import hygiene | P0 | ✅ Done | 3 / 3 | installable pkg, no sys.path hacks, lockfile, CI on editable install |
| E3 — CI + import smoke tests | P0 | ✅ Done | 2 / 2 | green core + non-blocking optional job |
| E4 — Decompose `stat.py` | P1 | ✅ Done | 2 / 2 | `dynamix.candidate_grid` extracted; golden-locked; stat re-exports |
| E5 — Test analytical core + coverage | P1 | ✅ Done | 3 / 3 | engine math + scoring under known-answer tests; coverage in CI |
| E6 — Resolve evolutionary stub | P2 | ✅ Done | 2 / 2 | real seeded GA; evo opt-in (expensive) |
| E7 — De-dupe rounding storage | P2 | ✅ Done | 1 / 1 | Behind flag |
| E8 — Cleanup & polish | P3 | ✅ Done | 4 / 4 | Anytime |
| **Total** | | **🟢** | **21 / 21** | |

**Suggested order:** E3 → E2 → E1 → E5 → E4 → E7, with E6 and E8 branching off.

---

## Task board

### E1 — Honest EV/ROI + calibration scoreboard `P0`
| Task | Status | Owner | PR / Commit | Notes |
|------|--------|-------|-------------|-------|
| E1.1 Pure economics function | ✅ | — | (pending) | `compute_portfolio_economics`; 4 strategy loops delegate to it |
| E1.2 Random-ticket control baseline | ✅ | — | (pending) | `random_ticket_baseline` + `build_value_pools_from_grid` (TRAIN-only, seeded) |
| E1.3 `q_any` calibration on EVAL | ✅ | — | (pending) | `qany_calibration` adapter reusing Brier/ECE |
| E1.4 Wire scoreboard into summary + console | ✅ | — | (pending) | `build_strategy_scoreboard`; `scoreboard` in summary JSON; orchestrator verdict block (quiet-safe) |

### E2 — Packaging & import hygiene `P0`
| Task | Status | Owner | PR / Commit | Notes |
|------|--------|-------|-------------|-------|
| E2.1 `pyproject.toml` + package metadata | ✅ | — | (pending) | `pip install -e .` works; `dynamix`+`opt` import w/o path hacks; extras independent |
| E2.2 Finish layout; entrypoint shims | ✅ | — | (pending) | stat→`dynamix.stat`, CLIs→`dynamix.entrypoints.*`, root shims; no sys.path hacks; console scripts run |
| E2.3 Pin deps + lockfile + target Python | ✅ | — | (pending) | `requirements.lock` (resolves fresh); CI now `pip install -e .[milp]` + lockfile job (3.11/3.12) |

### E3 — CI + import smoke tests `P0`
| Task | Status | Owner | PR / Commit | Notes |
|------|--------|-------|-------------|-------|
| E3.1 Import smoke tests | ✅ | — | `7ee09e1` | found+fixed `stat_report.py` import bug |
| E3.2 GitHub Actions workflow | ✅ | — | `700e1bb` | CI verified green on push: core 3.11/3.12 (blocking) + optional (non-blocking) all ✓ |

### E4 — Decompose `stat.py` `P1`
| Task | Status | Owner | PR / Commit | Notes |
|------|--------|-------|-------------|-------|
| E4.1 Golden candidate-grid characterization test | ✅ | — | (pending) | committed golden JSON; locks `build_candidate_grid_rows` output before the move |
| E4.2 Move logic to `src/dynamix`; re-exports | ✅ | — | (pending) | new `dynamix.candidate_grid`; `stat` re-exports same objects; orchestrator imports directly |

### E5 — Test analytical core + coverage `P1`
| Task | Status | Owner | PR / Commit | Notes |
|------|--------|-------|-------------|-------|
| E5.1 Poisson-binomial known-answer tests | ✅ | — | (pending) | found+fixed bug: `H>n` returned `prod(ps)` not 0 |
| E5.2 Ticket/portfolio scoring tests | ✅ | — | (pending) | known-answer tests for `score_ticket_q`/`compatibility_log_bonus`/`portfolio_q_any`/`build_ticket_pool_beam`; no defect (locks semantics) |
| E5.3 Skip-not-fail + coverage | ✅ | — | `700e1bb` | pipeline test skips w/o model runtime; coverage wired into CI (40% baseline) |

### E6 — Resolve evolutionary stub `P2`
| Task | Status | Owner | PR / Commit | Notes |
|------|--------|-------|-------------|-------|
| E6.1 Decision gate + honesty fix | ✅ | — | a6af8ae | `evo` excluded from `all`; opt-in, flagged on explicit select |
| E6.2 Implement evolutionary search (optional) | ✅ | — | (uncommitted) | real seeded GA over 4 hyperparams; deterministic + elitist |

### E7 — De-dupe rounding storage `P2`
| Task | Status | Owner | PR / Commit | Notes |
|------|--------|-------|-------------|-------|
| E7.1 Distinct-value grid encoding (flagged) | ✅ | — | (uncommitted) | `--statgrid-dedupe`; re-expanded losslessly on load |

### E8 — Cleanup & polish `P3`
| Task | Status | Owner | PR / Commit | Notes |
|------|--------|-------|-------------|-------|
| E8.1 Unify on `logging` | ✅ | — | (uncommitted) | `[OPT]`/`[STAT]` progress → module loggers; `--quiet` maps to level |
| E8.2 Prune config aliases | ✅ | — | (uncommitted) | removed PROJECT_ROOT/OUTPUT_PLOTS_DIR/DARTS_EPOCHS; readers repointed to canonical |
| E8.3 Committed artifacts | ✅ | — | (uncommitted) | untracked DynaMix-python gitlink + gitignore + README; DATA.csv kept, policy stated |
| E8.4 Scope determinism guarantee | ✅ | — | (uncommitted) | NFR-9 scoped to optimizer; determinism integration test |

---

## Progress log

Record dated entries as work lands (newest first). Example format:

```
- 2026-06-29 — Plan established; 0/21 tasks started. Baseline: orchestrator import fixed,
  docs + tooling in place (see git history through commit 1bec389).
```

- 2026-07-03 — **Docs: conda (path-based env, CUDA GPU) install alternative** (`0343a65`). Added
  `installation_guide.md` §2b — a `conda create -p <path>` prefix-env route (environment lives in a
  chosen folder, easy to locate/delete) on Python 3.11 with a CUDA build of PyTorch. Expands a
  user 5-step draft with correct commands: the required `pip install -e . --no-deps` the draft
  omitted (so `dynamix`/`opt` import and console scripts exist), installing the CUDA `torch` from
  the official index *before* `darts` (which otherwise drags in a CPU-only wheel), GPU verification
  (`torch.cuda.is_available()`, `device.describe_device()` → `GPU (CUDA)`), and the `DARTS_FORCE_GPU`
  guard. Adds a §2 pointer and a CUDA troubleshooting row. Docs-only; no code change.
- 2026-07-03 — **Live-testing fix: Tkinter GUI value-clamp + Darts progress** (`e388f2f`). The
  Tkinter GUI (`gui.py`) is a separate display path from the CLI/webapp and still showed raw
  rounded model values, so it could render an impossible ball number (a `0` or out-of-range), and
  `_round_half_up` turned NaN/errors into a misleading `0`. Added `_round_clamp_ball(value, ts)`:
  round half-up, clamp into `C.TS_VALUE_DOMAINS`, and return `None` for missing/non-finite so the
  table shows `-` instead of `0`; wired into the DynaMix, PCE, and Darts rows. This closes the
  implausible-value bug across **all** display paths (CLI `format_ball_val`, Stage-3 tickets, webapp,
  Tkinter GUI). Also fixed the GUI progress bar freezing during Darts (`darts_core` has no progress
  hook): emit coarse 0%/100% `progress_model` events around the Darts call so the overall bar
  advances between models (consistent with DynaMix's coarse callback); no `darts_core` change.
  Tests `tests/core_unit/test_gui_forecast_display.py`, tkinter-guarded to skip on headless boxes
  (matching the existing `test_gui_imports_or_skips_without_display`). Suite: **185 tests, OK
  (skipped=9 here without tkinter/model runtime)**. Post-plan maintenance.
- 2026-07-03 — **Live-testing fix: webapp live progress bar now tracks train/optimize/forecast**
  (`1aedbc5`). The Streamlit live-job panel scrapes an `X/Y` pair from the CLI log (preferring
  lines with the word "progress") plus an `eta=` token, then renders `st.progress`. Three gaps made
  it unreliable. **(1) Training** logged `[STAT] Step n/total … | ETR: Xs` — no "progress" keyword
  and an `ETR:` value `parse_eta` can't read — so it showed no ETA and relied on the weak fallback;
  worse, a stale full-rebuild `progress: 512/512 (100%)` line could pin the bar at 100% during the
  real backtest. Fixed by emitting the canonical `[STAT] progress: n/total (…%) | elapsed=… |
  eta=H:MM:SS` (added `_fmt_hms` to `dynamix.stat`); since the parser prefers the *latest* progress
  line, the live backtest line now wins. **(2) `parse_progress`** could be hijacked by a date/path
  `d/d/d` pair (e.g. `30/05/2017`) — hardened the `_NUM_PAIR` regex with lookarounds to skip those.
  **(3) Forecast** emitted no progress at all — added six coarse `[OPT][forecast] progress: k/6
  (stage)` checkpoints across `_run_forecast` (grid resolved → loaded → engine fit → candidate grid
  → tickets → report). Optimize already worked (`opt_strategies` prints `[OPT][stage] progress: X/Y
  … eta=…`). Tests `tests/webapp/test_progress_parsing.py` (eta parse, latest-supersedes-stale,
  date pairs ignored, forecast stages). Suite: **181 tests, OK (skipped=5)**. Post-plan maintenance.
- 2026-07-03 — **Live-testing fix: forecast values constrained to each series' valid domain.**
  Three commits fixing implausible forecast output surfaced during live testing — a next-step
  ticket contained a `0`, below every series minimum. Root cause: candidate ball values were
  never clamped to a valid range (rounded model forecasts, incl. undershoots to 0, flowed
  straight through; the truth-frequency fallback also returned a literal `0` sentinel).
  **(1) `e006a52` — Stage-3 tickets:** added per-series `ts_value_domains` (TS_1..5 = 1..50,
  TS_6/7 = 1..12) to `opt.OptConfig` with `domain_for`/`clamp_value`; `ConditionalProbEngine`
  now clamps candidate values in `build_shortlists_for_step`, and `_fallback_value_for_ts`
  returns the series minimum instead of `0` (kept out of `config_identity` so existing runs still
  resume and simply get corrected values). Regression test
  `tests/optimization/test_candidate_value_clamp.py` (with a guard so it can't go vacuous).
  **(2) `5377c87` — Stage-1 console table:** added a mirrored `TS_VALUE_DOMAINS` to
  `dynamix.constants` and replaced `format_val` (raw float, 2 decimals) with
  `format_ball_val(val, ts)` (half-up round + clamp) across single and batch modes; missing
  values still render `N/A`. Tests `tests/core_unit/test_forecast_display.py`.
  **(3) `256cef9` — docs:** `User_manual.md` troubleshooting note that forecast numbers are now
  whole and in-range. Display/selection only — no model or grid semantics changed; `opt/` keeps
  its own domain copy since it's a standalone package. Suite: **177 tests, OK (skipped=5)**.
  Post-plan maintenance (outside the 21 epic tasks).
- 2026-07-01 — **E6.2 done → Epic E6 complete (2/2); plan finished 21/21.** Replaced the
  `run_evolutionary` deterministic stub with a real seeded genetic algorithm over the four strategy
  hyperparameters `{max_overlap_k, shortlist_m, beam, hit_threshold}`. Fitness is the EVAL portfolio
  economics (total `net_eur`, which ranks identically to E1 `edge_eur` since the random baseline is
  genome-independent), computed by a shared `_eval_params_over_eval` helper that runs the same
  per-step greedy selection as the other strategies (the "share fitness with strategy eval"
  refactor). Selection (tournament), uniform crossover, and per-gene mutation are all driven by one
  `random.Random(cfg.seed)`; genome evaluations are memoized and deterministic, so the whole search
  is reproducible under seed. Generation 0 seeds the configured defaults, elitism carries the best
  genome forward, and the returned best is taken over every genome evaluated — guaranteeing it's
  never worse than the initial best. Red test `tests/optimization/test_evolutionary.py`
  (`test_evolution_is_deterministic_under_seed`, `test_evolution_improves_or_matches_initial_fitness`)
  over a synthetic StatGrid; `TestOptConfig` gained the evo fields. Since `evo` is no longer a stub,
  the E6.1 gate was reframed from "experimental stub" to "opt-in (expensive)":
  `EXPERIMENTAL_OPTIMIZERS`→`NON_DEFAULT_OPTIMIZERS`, `experimental_optimizers_selected`→
  `non_default_optimizers_selected`, and the CLI help / orchestrator note now describe evo honestly
  (still excluded from `--optimizer all` for cost). Suite: **111 tests, OK (skipped=5)**. **21 / 21**.
- 2026-07-01 — **E8.4 done → Epic E8 complete (4/4); determinism claim scoped.** Reworded SRS
  **NFR-9** to scope reproducibility to the **optimizer (Stage 3) only**: given an identical
  candidate grid + config, optimizer outputs are reproducible (fixed seeds, deterministic feature
  ordering, deterministic fill-to-K), but the claim explicitly does **not** cover Stage-1
  forecasting or the Stage-2 backtest — torch models + multiprocessing workers are not
  bit-reproducible, so the StatGrid is a fixed *input* to the guarantee, not a reproducible
  *output*. Added `tests/integration/test_optimizer_determinism.py`: runs the real optimizer path
  (grid → truth tables → conditional-prob engine → greedy) twice over a deterministically-generated
  synthetic StatGrid and asserts identical `summary` + byte-identical `diag_rows`; plus a seeded
  random-baseline check (same seed reproduces exactly; different seed differs). Torch-free (reuses
  the `tests/_builders` synthetic grid + `TestOptConfig` harness). Suite: **109 tests, OK (skipped=5)**.
  **20 / 21** (only optional E6.2 remains).
- 2026-07-01 — **E8.3 done → committed-artifact hygiene (E8 now 3/4).** `DynaMix-python/` was
  committed as a *dangling gitlink* (git mode `160000`, a submodule pointer) with no `.gitmodules`
  — cloning produced a confusing empty submodule whose commit couldn't resolve. Untracked it
  (`git rm --cached DynaMix-python`), added `DynaMix-python/` to `.gitignore` (the external DynaMix
  repo is placed there at runtime and loaded onto `sys.path` by `dynamix_core`), and documented the
  placeholder's purpose in the README (fails soft when absent). `DATA.csv` policy decision (user
  choice): **kept in git** as the canonical reference draw history — it's public lottery results
  (no secrets/PII), the single required input the suite/pipeline assume at repo root; README now
  states this and points at `DYNAMIX_DATA_FILE` for out-of-repo history. Red test
  `tests/contract/test_repo_artifacts.py`: no committed gitlinks (scans `git ls-files -s` for mode
  `160000`; skips if git absent), `DynaMix-python/` gitignored, and README documents both policies.
  Suite: **107 tests, OK (skipped=5)**. **19 / 21**.
- 2026-07-01 — **E8.2 done → pruned dead config aliases (E8 now 2/4).** Removed three
  backward-compat aliases from `constants.py`: `PROJECT_ROOT` (→ `REPO_ROOT`), `OUTPUT_PLOTS_DIR`
  (→ `OUTPUT_GRAPHS_DIR`), `DARTS_EPOCHS` (→ `DARTS_N_EPOCHS`). The plan's "nothing reads them"
  premise held only for `OUTPUT_PLOTS_DIR`; `PROJECT_ROOT` was read by `data_utils` (+ asserted by
  `test_constants`) and `DARTS_EPOCHS` by `darts_core` and the `fix_darts_install` maintenance tool
  — all via `getattr(C, …, fallback)`. To satisfy the AC ("zero references before deletion") without
  losing behavior, the readers were first repointed to the canonical constants (the aliases were
  exact duplicates, so behavior is identical): `data_utils` → `REPO_ROOT`, `darts_core` →
  `DARTS_N_EPOCHS`, `fix_darts_install` → `DARTS_N_EPOCHS` (local var renamed too), `test_constants`
  → `REPO_ROOT`, and stale `dynamix_core` doc comments updated. Red test
  `tests/contract/test_no_dead_config_aliases.py` pins both halves: the names are no longer defined
  on `constants`, and no source under `opt/` + `src/dynamix/` + `tools/` references them. (The
  unrelated module-local `PROJECT_ROOT` in `tests/test_checkpoint_loop.py` is a different symbol and
  out of scan scope.) Suite: **104 tests, OK (skipped=5)**. **18 / 21**.
- 2026-07-01 — **E8.1 done → long-run output unified on `logging` (E8 now 1/4).** Replaced the
  `[OPT]` (orchestrator, 71 sites incl. multi-line) and `[STAT]` (`dynamix.stat` backtest, 10 sites;
  `candidate_grid` darts fail-soft warning) `print()` calls with module loggers. Orchestrator gains
  `log = logging.getLogger("dynamix.opt")` + `_setup_opt_logging(quiet)` (stdout console handler,
  bare `%(message)s` so output is byte-identical, idempotent, `propagate=False`); `--quiet` now maps
  to log level (INFO→WARNING, suppressing progress). `dynamix.stat` reuses its existing root logging;
  `candidate_grid`'s import-time warning became `log.warning`. Bulk conversion done via an AST
  transform (byte-offset splicing to survive unicode like `⇒`), stripping `flush=True`. Scope is the
  exact `[OPT]`/`[STAT]` progress tags: `[STAT-REPORT]` in `stat_report.py` is deliberately left as
  `print()` — it's report *content* captured to a `.txt` via `sys.stdout` redirection, not
  level-controlled progress. Red test `tests/contract/test_logging_unified.py::test_no_bare_bracket_prints_in_sources`
  scans `opt/` + `src/dynamix/` (regex tolerates multi-line `print(\n "[OPT]…")`; exact closing `]`
  so `[STAT-REPORT]` is out of scope). Suite: **102 tests, OK (skipped=5)**. **17 / 21**.
- 2026-07-01 — **E6.1 done → honesty gate for the evolutionary stub (E6 now 1/2).** `run_evolutionary`
  is a deterministic stub but was silently included in `--optimizer all`. Added an optimizer registry
  to `opt.opt_config`: `ALL_OPTIMIZERS` + `EXPERIMENTAL_OPTIMIZERS = {"evo"}`. `which_optimizers()`
  now expands `all` to production optimizers only (`{greedy, milp, bandit}` — evo excluded); evo stays
  explicitly selectable (opt-in) via `--optimizer evo`. New `OptConfig.experimental_optimizers_selected()`
  surfaces experimental picks; the orchestrator prints a clear `WARNING: experimental/stub optimizer(s)
  selected` before running, and the `--optimizer` help/`optimizer` field now label evo experimental.
  Red test `tests/contract/test_optimizer_choices.py::test_evo_marked_experimental` (registry membership,
  `all` excludes evo, explicit evo selectable + flagged, non-experimental picks flag nothing) — no
  torch/darts needed. E6.2 (real evolutionary search) remains optional. Suite: **101 tests, OK (skipped=5)**.
  **16 / 21**.
- 2026-07-01 — **E7.1 done → Epic E7 complete (1/1).** Distinct-value candidate-grid encoding
  behind the `--statgrid-dedupe` exporter flag. The 7 rounding modes only differ at `.5`
  boundaries, so a `(dataset_index, ts, model)` cell usually yields ≪7 distinct `rounded`
  integers; storing one row per distinct value cuts export/disk I/O ~7×. Added
  `dedupe_candidate_grid_rows` + `build_candidate_grid_rows_deduped` to `dynamix.candidate_grid`
  (collapse by `(dataset_index, ts, model, rounded)`, carry sorted `rounding_ids` e.g. `"1,3,5,6"`,
  representative `rounding_id = min`), and `expand_deduped_grid` to `opt.opt_data` (wired into
  `load_statgrid_run` right after the part concat). **Hard invariant — optimizer input unchanged:**
  the candidate features (`consensus_count`, abs_err percentile, rank) depend on row multiplicity,
  so the load path re-explodes each deduped row back to one row per rid and re-sorts to the exact
  legacy order (cells by first appearance, ids ascending) — byte-for-byte identical. `expand_` is a
  pure pass-through when `rounding_ids` is absent (legacy grids untouched). Red test
  `tests/contract/test_grid_dedupe.py` (4 cases: no distinct value lost, strict row-count drop,
  round-trip identity, legacy pass-through) drove it. Suite: **100 tests, OK (skipped=5)**. **15 / 21**.
- 2026-06-29 — **E4 epic complete (2/2) → `stat.py` decomposed.** E4.1: added
  `tests/contract/test_candidate_grid_golden.py` with a committed golden JSON snapshot of
  `build_candidate_grid_rows` (2 TS × 2 models × 7 rounding modes; preds on `.5` boundaries so all
  seven modes differ) — a behavior lock before moving code. E4.2: extracted the forecast-collection
  + candidate-grid logic out of the ~1600-line `dynamix.stat` god-module into a new
  `src/dynamix/candidate_grid.py` (`RoundingMode`/`apply_round`/`rounding_mode_id`,
  `_forecast_single_series`, `collect_model_forecasts_for_step`, `build_candidate_grid_rows`, plus
  the fail-soft model-adapter import block and `TS_LIST`/`MODEL_NAMES`/`DARTS_MODEL_TYPES`).
  `dynamix.stat` now re-imports every name (back-compat: `stat.X is candidate_grid.X`, verified) and
  the orchestrator imports the collector/builder directly from the package module. New
  `tests/integration/test_orchestrator_uses_module.py` asserts the same-object identity and no
  load-by-path. Golden + `test_stat_logic` + the CLIs (`stat.py`/`orchestrator.py`/console scripts)
  all green. Suite: **96 tests, OK (skipped=5)**. **14 / 21**.
- 2026-06-29 — **E5.2 done → Epic E5 complete (3/3).** Added `tests/optimization/test_engine_scoring.py`
  with hand-computed known-answer tests for the scoring core: `portfolio_q_any` (`1−Π(1−q)`),
  `compatibility_log_bonus` (pair/triple `weight·Σ log(1+count)`, and the disabled→0 path),
  `score_ticket_q` (`clip(q·exp(bonus), 1e-9, 1−1e-9)` — verified the formula plus both clip
  rails), and `build_ticket_pool_beam` (orders by Σ log p, respects beam width, dedupes a
  repeated value keeping its best score). Tests inject `p_hit`/counts directly via a minimal
  unfitted `ConditionalProbEngine` (+ hand-built `TruthHistoryTables`), so they need no
  torch/darts/chaospy/pulp. All passed first run — the scoring math was already correct, so this
  is a pure regression safety-net (no defect, unlike E5.1). Suite: **90 tests, OK (skipped=5)**.
  **12 / 21**.
- 2026-06-29 — **E5.1 done → found+fixed a real bug.** Added `tests/core_unit/test_poisson_binomial.py`
  with closed-form known-answer tests for `poisson_binomial_prob_ge` (reduces to `scipy.stats.binom.sf`
  when all p equal; exact hand cases; H<=0 and H>n boundaries). `test_H_gt_n_is_zero` failed Red:
  the function clamped `H = max(0, min(H, n))`, so an impossible threshold (`H>n`) returned
  `P(>=n) = prod(ps)` (e.g. `pb([0.5,0.5,0.5], 4) → 0.125`) instead of `0.0`. Fixed the boundary
  guards (H<=0 ⇒ 1.0, H>n ⇒ 0.0) with no change to the in-range DP. In practice `H<=n` always held
  (H is the hit threshold ≤ #positions), so no prior result shifted; the existing bounds/monotonic
  test and `score_ticket_q` callers are unaffected. Suite: **81 tests, OK (skipped=5)**. **11 / 21**.
- 2026-06-29 — **E1 epic complete (4/4) → honest scoreboard.** The optimizer now ships a blunt
  EV/ROI + calibration verdict. E1.1 `compute_portfolio_economics` (pure `{gross,cost,net,best_hits}`)
  is the single source of payout math — the four strategy loops (greedy/milp/bandit/evo) now
  delegate to it (note: `eval_summary` aggregates per-draw `profit` and never duplicated the
  per-ticket payout math, so the dedup target was the strategy loops). E1.2 `random_ticket_baseline`
  samples each position from TRAIN-only observed pools (`build_value_pools_from_grid`, leakage-safe,
  seeded → deterministic) as the fair −EV control. E1.3 `qany_calibration` adapter reuses
  Brier/ECE on `(q_any, success)` pairs. E1.4 `build_strategy_scoreboard` composes them into a
  per-strategy `{realized_ge_H_rate, base_rate_ge_H, qany_ece, qany_brier, net_eur,
  baseline_net_eur, edge_eur}`; `write_final_summary` writes a `scoreboard` block to the summary
  JSON and the orchestrator prints a one-block verdict (skipped under `--quiet`, file still
  written). New tests: `test_economics`, `test_baseline`, `test_qany_calibration` (optimization),
  `test_final_summary_scoreboard` (contract). Suite: **76 tests, OK (skipped=5)**. No existing
  strategy selection/diagnostics behavior changed. **10 / 21**.
- 2026-06-29 — **E2.3 CI fix.** First E2.3 push went red: the `lockfile` job failed on Python
  3.11 because the lock pins numpy 2.5.0 (requires >=3.12). The lock is a 3.12+ snapshot; scoped
  its CI job to 3.12 and documented that 3.11 uses the pyproject floors (the `core` 3.11 job
  passed). Other jobs were green.
- 2026-06-29 — **E2.3 done → Epic E2 complete (3/3).** Added `requirements.lock` (pinned
  core + `milp` runtime; verified it resolves a full fresh install). Switched CI to the editable
  package: `core` and `optional` jobs now `pip install -e .[milp] ...`, and a new blocking
  `lockfile` matrix job (3.11/3.12) installs `requirements.lock` + the package and smoke-imports
  it. `test_packaging.py` gains lockfile assertions. `requires-python >=3.11`. Suite: 61 tests,
  OK (skipped=5). **6 / 21**. CI cross-version verification pending push.
- 2026-06-29 — **E2.2 done.** Moved entrypoints into the package: `stat.py` → `dynamix.stat`
  (kills the `import stat` stdlib collision), and `run_cli`/`orchestrator`/`stat_report`/`gui`
  → `dynamix.entrypoints.*`. Removed all `sys.path` bootstrapping and the orchestrator's
  load-by-path (`_import_project_stat_module`); orchestrator now does `from dynamix import stat`.
  Repo-root `*.py` are thin shims; four `dynamix-*` console scripts run end-to-end (`--help`
  exit 0). New `test_no_sys_path_insert_in_sources` guards against regressions (one sanctioned
  exception: `dynamix_core` extends the path to load the *external* DynaMix model repo). Docs
  synced: CLAUDE.md, README.md (install step), architecture.md. Suite: 61 tests, OK (skipped=5).
  **5 / 21**. Follow-ups: E2.3 (pin/lock deps; switch CI to `pip install -e .[milp]`); the deep
  `SRS.md` / `architectural_and_functional_analysis.md` still describe the pre-E2.2 module
  locations and want a refresh.
- 2026-06-29 — **E2.1 done.** Added `pyproject.toml` (PEP 621): `dynamix-lottery` package
  discovering namespace `dynamix` (src/) + regular `opt` (root); core deps; extras
  `milp`/`models`/`gui`/`dev`; four `dynamix-*` console scripts (targets wired in E2.2).
  `tests/core_unit/test_packaging.py` pins the manifest. Verified: `pip install -e .` succeeds,
  and from outside the repo `import dynamix.constants` / `import opt.opt_config` work with **no
  sys.path hacks**. Extras install independently. Suite: 60 tests, OK (skipped=5). **4 / 21**.
  Note: console scripts are declared but not runnable until E2.2 moves the entrypoints into
  `dynamix.entrypoints`.
- 2026-06-29 — **E3.2 + E5.3 done.** Added `.github/workflows/ci.yml` (blocking core job on
  Python 3.11/3.12 from `requirements.txt` + pulp + coverage; non-blocking optional-deps job).
  To make the core job green, completed E5.3: `test_full_pipeline_simulation` now *skips* when
  no model runtime (torch/darts/chaospy) is installed instead of failing, and coverage is wired
  into CI (40% baseline). Local suite: 54 tests, **OK (skipped=5)**, 0 failures. CI itself is
  unverified until pushed to GitHub (Actions can't run locally). **3 / 21**.
- 2026-06-29 — **E3.1 done** (`tests/integration/test_entrypoints_import.py`). Smoke test
  surfaced and fixed a real bug: `stat_report.py`'s `_import_project_stat_module()` could never
  find the repo-root `stat.py` (it relied on `import stat`, which resolves to the stdlib);
  now loads it by file path like `orchestrator.py`. Suite: 54 tests, only the pre-existing
  `test_full_pipeline_simulation` fails (deferred to E5.3). **1 / 21**.
- 2026-06-29 — Plan established; **0 / 21** tasks started. Baseline at commit `1bec389`:
  `orchestrator.py` import fixed; docs (architecture, AS-IS, SRS, analysis, ROADMAP, TDD_PLAN)
  and tooling (jcodemunch code index, jdocmunch doc index, `.venv` + core deps) in place.
