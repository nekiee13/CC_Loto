# E10 independent second method — 2026-11-16

Declared mode is Single-agent. No separate reviewer or agent session was used. This pass
started from the priority list and reopened current source, historical documents, native
test assertions/logs, approved synthetic outcomes, and the official PyPI release record.
It did not treat the original finding card as proof. Verdicts below assess the **stated
scope** of each finding, not a newly inferred breach of product requirements.

The ten review items are the nine currently confirmed findings plus F-008, the next
candidate. F-009 was also checked because D-10 displays it. “Agreed” means independent
evidence supports the limited statement; “unclear” means a decisive contract or runtime
oracle is missing.

| ID | Verdict | Independent check and boundary |
|---|---|---|
| F-010 | Agreed | `requirements.lock` pins `pandas==3.0.4`; [PyPI](https://pypi.org/project/pandas/3.0.4/) calls it yanked for reported datetime-related segfaults. The first pip-warning log was overwritten; no crash observed. |
| F-012 | Agreed | `runner.start_job` opens `logf`; `is_running`/`returncode` do not close it; `stop_job` closes only on explicit stop. The native Windows test and aggregate log show the cleanup error. |
| F-011 | Agreed | Source has two `sys.path.insert` calls at lines 214/218; native integration guard rejects source-level path manipulation, and aggregate log records that failure. |
| F-005 | Agreed | Date coercion creates `NaT`, filters invalid rows before a dropped-date count; approved S02 retained two of three. Requirement impact remains open. |
| F-006 | Agreed | `dropna(how="all")` precedes `initial_len`, so that row cannot enter the later dropped-row count; approved S05 retained two of three. Requirement impact remains open. |
| F-007 | Agreed | Integer fields use `to_numeric(...).fillna(0).astype(int)`; approved S07 observed malformed index becoming zero. The all-zero warning does not cover a mixed row set. |
| F-001 | Agreed | Current `docs/architecture.md` says packaging and requirements are absent while `pyproject.toml` and `requirements.txt` exist; the same paragraph is internally inconsistent. Documentation drift only. |
| F-002 | Agreed | Architecture says repo-root DATA.csv is the input; current constants accept `DYNAMIX_DATA_FILE`. Documentation drift only. |
| F-003 | Agreed | Dated `docs/AS-IS.md` describes root shim bootstrap/import mechanics; current `orchestrator.py` only imports and calls the package entry point. Historical drift, not a fault in the dated snapshot. |
| F-008 | Unclear | `stat` and `opt_state` use pickle and report accepts an explicit checkpoint path. Security impact requires a defined trusted-artifact boundary; no untrusted-file execution was attempted. Candidate remains. |
| F-009 (extra) | Unclear | Static candidate rounding/truth conversion can produce a zero/zero hit, but the accepted truth domain and a scoped numerical runtime oracle were not established. Candidate remains. |

There was no disagreement requiring a status reversal. D-10 still has nine confirmed
findings and two candidates. This same-session second method has lower independence
than a reviewer who has not seen earlier reasoning; G4 can request that additional
review without silently claiming it occurred.
