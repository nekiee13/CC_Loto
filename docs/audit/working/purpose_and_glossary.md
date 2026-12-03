# E2 purpose and glossary (working)

## Purpose statement

[Observed] The repository packages a Python application named `dynamix-lottery` with CLI,
backtest, optimizer, report, and GUI console entry points
(`pyproject.toml:5-10 @ B-20261115-1345`, `pyproject.toml:32-39 @ B-20261115-1345`).
[Inferred] Its intended users supply a history of seven positional draw series; the code and
current product overview describe forecasting those series, rolling-origin backtesting into a
candidate grid, and selecting a portfolio of up to five seven-value tickets
(`README.md:3-10 @ B-20261115-1345`, `docs/SRS.md:23-29 @ B-20261115-1345`,
`src/dynamix/constants.py:94-118 @ B-20261115-1345`,
`opt/opt_config.py:103-104 @ B-20261115-1345`).
[Unknown] Whether those workflows execute correctly on this environment remains unverified
until G3 authorizes runtime checks. No claim of predictive efficacy is made.

## Shared glossary

The following terms are descriptive, not a new normative specification. The SRS definitions at
`docs/SRS.md:35-44 @ B-20261115-1345` are the primary wording source, checked against named code
where possible.

| Term | Meaning | Evidence |
| --- | --- | --- |
| Draw event | One row of historical draw data; row order identifies an event in event mode. | `docs/SRS.md:37 @ B-20261115-1345`; `src/dynamix/constants.py:118-129 @ B-20261115-1345` |
| TS / position | One of seven ordered series, `TS_1` to `TS_7`. | `docs/SRS.md:36 @ B-20261115-1345`; `src/dynamix/constants.py:94-101 @ B-20261115-1345` |
| EventID | Row-order event identity in the default event index mode. | `src/dynamix/constants.py:118-129 @ B-20261115-1345` |
| Forecast horizon (FH) | Number of future steps requested; default global FH is one. | `src/dynamix/constants.py:157-158 @ B-20261115-1345` |
| Rolling-origin backtest | Repeatedly forecast from earlier history and compare with later known events. | `docs/SRS.md:23-29 @ B-20261115-1345`; implementation to trace in E4 |
| Candidate grid / StatGrid | Table of candidate predictions by step, series, model, and rounding, with realized outcomes/labels when available. | `docs/SRS.md:38-39 @ B-20261115-1345` |
| Hit | Rounded candidate equals the realized value at a position. | `docs/SRS.md:39 @ B-20261115-1345` |
| Ticket | Seven integers, one per position. | `docs/SRS.md:40 @ B-20261115-1345` |
| H / hit threshold | Minimum number of matching positions for success. | `docs/SRS.md:43 @ B-20261115-1345`; `opt/opt_config.py:112 @ B-20261115-1345` |
| q | Modelled chance that a ticket reaches H hits. | `docs/SRS.md:41 @ B-20261115-1345` |
| q_any | Modelled chance at least one ticket in the portfolio reaches H hits. | `docs/SRS.md:42 @ B-20261115-1345` |
| Portfolio | Selected set of tickets, capped by configuration at five by default. | `README.md:3-5 @ B-20261115-1345`; `opt/opt_config.py:103-104 @ B-20261115-1345` |
| Run ID | Identifier for a StatGrid or optimizer run. | `docs/SRS.md:44 @ B-20261115-1345` |
| Checkpoint | Saved intermediate backtest/run state used for resuming or reporting. | `README.md:58-65 @ B-20261115-1345` |
| Diagnostics | Reports and plots describing run, calibration, or optimizer behavior. | `README.md:69-70 @ B-20261115-1345` |
| Optional model family | A forecast family that may be unavailable without its optional dependency and should fail soft. | `pyproject.toml:21-29 @ B-20261115-1345` |

Open terminology or behavioral conflicts move to `open_questions.md` rather than being resolved
by this glossary alone.
