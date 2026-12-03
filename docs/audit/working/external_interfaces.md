# E3 outside interfaces (static review)

The complete call-site census is `../evidence/interfaces.csv` (189 static candidates across
58 files). It includes test code and some false-positive method names such as string `replace`,
so the rows below are the manually reviewed major product boundaries. They are observations
from current source, not proof of a successful run.

| Boundary | Direction / format | Current-file evidence | OS / safety note |
| --- | --- | --- | --- |
| Historical draw input | Read CSV using pandas | `src/dynamix/data_utils.py:300-333 @ B-20261115-1345` | Path may be explicit or overridden; `DATA.csv` contents remain excluded from this audit. Loader calls `ensure_output_dirs()` before reading. |
| Output root and reports | Write directories, JSON/text/CSV | `src/dynamix/constants.py:49-59,77-83 @ B-20261115-1345`; `src/dynamix/entrypoints/orchestrator.py:384-395 @ B-20261115-1345` | Default under repo-root `Output`, but environment override exists. |
| StatGrid exports and checkpoints | Write gzip parts, manifest, schema, checkpoint | `src/dynamix/stat.py:400,438,450,644-661 @ B-20261115-1345` | Run-scoped output; no real-data execution before G3. |
| Optimizer state | Read/write gzip and JSON state | `opt/opt_state.py:21-66 @ B-20261115-1345` | Atomic temp-file rename; exact directory from `OptConfig`. |
| Report file | Write text | `src/dynamix/entrypoints/stat_report.py:31-39 @ B-20261115-1345` | Caller supplies output path. |
| Streamlit launcher | Spawn subprocess/local web server | `src/dynamix/webapp/launch.py:20-37 @ B-20261115-1345` | Uses current Python interpreter; optional GUI extra. |
| Webapp runner | Spawn subprocess | `src/dynamix/webapp/runner.py:107-126 @ B-20261115-1345` | Exact child command and output paths need E4 tracing. |
| Tkinter open action | OS-specific file open / subprocess fallback | `src/dynamix/entrypoints/gui.py:259-267 @ B-20261115-1345` | Windows `os.startfile` branch; other OS paths use subprocess. |
| GPU availability | Query CUDA via optional torch | `src/dynamix/constants.py:164-170 @ B-20261115-1345`; `src/dynamix/device.py:25-32 @ B-20261115-1345` | Hardware availability affects device choice. |
| External model source | Import from optional `model` / `utilities` source tree | `src/dynamix/dynamix_core.py:223-237 @ B-20261115-1345` | Network/download behavior is not established by this repository's import lines. |

No direct database client or HTTP request call was found by the focused source-pattern search;
that is a bounded static observation, not a proof that dependencies never use network access.
No credentials or network-address values are copied here. Additional call sites require E4/E5
review before the interface inventory is declared exhaustive.
