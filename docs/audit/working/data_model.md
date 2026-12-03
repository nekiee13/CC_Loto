# E3 main data structures (static)

`../evidence/data_model.csv` records 21 top-level product/auxiliary classes, their annotated
fields, defining lines, and dataclass status. The main structures are:

| Structure | Role | Defining evidence |
| --- | --- | --- |
| `OptConfig` | Frozen optimizer settings: paths, slicing, lottery domains, economics, model and strategy choices. | `opt/opt_config.py:67-160 @ B-20261115-1345` |
| `CandidateKey` | Candidate identity by series, model, rounding, and integer value. | `opt/opt_engine.py:62-68 @ B-20261115-1345` |
| `TSShortlistItem` | Forecast candidate value plus prediction, error, and hit probability. | `opt/opt_engine.py:70-78 @ B-20261115-1345` |
| `EngineFitInfo` | Training-row count and feature names for conditional probability fit. | `opt/opt_engine.py:80-84 @ B-20261115-1345` |
| `TruthHistoryTables` | Counts and recency tables used as optimizer features. | `opt/opt_features.py:15-42 @ B-20261115-1345` |
| `StrategyResult` | Chosen state, summary, and diagnostic rows from a strategy. | `opt/opt_strategies.py:29-34 @ B-20261115-1345` |
| `ValidationResult` | Webapp input validation result. | `src/dynamix/webapp/data_io.py:50-56 @ B-20261115-1345` |
| `ForecastView` | Webapp view of ticket forecasts and `q_any`. | `src/dynamix/webapp/results.py:33-47 @ B-20261115-1345` |
| `Job` | Spawned webapp runner process and log path. | `src/dynamix/webapp/runner.py:106-112 @ B-20261115-1345` |

The key relationships in D-08 are backed by `ConditionalProbEngine.__init__` receiving
`OptConfig` and `TruthHistoryTables` (`opt/opt_engine.py:104 @ B-20261115-1345`), its fit info
creation (`opt/opt_engine.py:184 @ B-20261115-1345`), its shortlist creation
(`opt/opt_engine.py:239-344 @ B-20261115-1345`), and strategy functions receiving `OptConfig`
and returning `StrategyResult` (`opt/opt_strategies.py:15-55,438 @ B-20261115-1345`).

Main file/data formats seen statically: input CSV (`src/dynamix/data_utils.py:300-333`),
StatGrid gzip parts and JSON schema/manifest (`src/dynamix/stat.py:400-450`), optimizer state
gzip/JSON (`opt/opt_state.py:21-66`), and `forecast.json`
(`src/dynamix/entrypoints/orchestrator.py:384-395`). These references all use
`B-20261115-1345`. Field-level contracts and transformations belong to E5.
