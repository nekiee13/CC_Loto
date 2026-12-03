# CC_Loto audit glossary — B-20261115-1345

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
| Rolling-origin backtest | Repeatedly forecast from earlier history and compare with later known events. | `docs/SRS.md:23-29 @ B-20261115-1345`; implementation traced in working/E4_workflows.md |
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
| CSV | Comma-separated values, the input and StatGrid table format. | `README.md:34-43 @ B-20261115-1345` |
| CLI | Command-line interface; the root shims and installed console scripts provide one. | `pyproject.toml:32-39 @ B-20261115-1345` |
| GUI / Tk / Streamlit | Graphical interface; Tk is the desktop interface and Streamlit is the local web interface. | `src/dynamix/entrypoints/gui.py:975-991`; `src/dynamix/webapp/launch.py:20-35 @ B-20261115-1345` |
| PCE-NARX / Darts | Optional forecasting model families; their full runtime behavior was not verified here. | `docs/SRS.md:127-139 @ B-20261115-1345` |
| MILP | Mixed-integer linear programming, one optional optimizer strategy. | `opt/opt_config.py:261-266 @ B-20261115-1345` |
| JSON / SVG | Text data format for forecast output / vector image format for rendered diagrams. | `src/dynamix/entrypoints/orchestrator.py:382-395`; `diagrams/diagram_register.md @ B-20261115-1345` |
| AST | Abstract syntax tree, used by this audit for static Python source analysis. | `working/E1_summary.md @ B-20261115-1345` |

Open terminology or behavioral conflicts move to `working/open_questions.md` rather than being resolved
by this glossary alone.
