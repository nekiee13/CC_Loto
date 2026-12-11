# StatGrid formats

A Stage 2 run and a merged database both contain CSV shards and may both have a file named
`schema.json`. Read its `schema_version` as a JSON string. Stage 3 prints the detected
version and directory on every load. The merge CLI prints the same diagnostic for each
source, including its append baseline.

| Namespace and tag | Producer | Stage 3 optimize / forecast | Merge input supplied by --runs or --latest | Existing --db-dir in append |
| --- | --- | --- | --- | --- |
| Export `0` | Historical runs without schema.json. The reader also accepts the explicit string `"0"`. | Yes | Yes | Refused |
| Export `1.1` | Stage 2 CandidateGridExporter, plain or compressed rounding identities | Yes | Yes | Refused |
| Merge database `db-1.0` | tools/statgrid/statgrid_merge.py | Yes, when selected by path | Refused | Yes |

Only an absent metadata file implies legacy. Malformed JSON, null, a missing tag and
numeric tags such as `1.1` are damaged metadata. An unknown string identifies an
unsupported version. Both errors take precedence over shard discovery for that directory.
For a future version, use a reader that supports the named version. For damaged metadata,
restore it from the original run or re-export. Removing damaged metadata loses the evidence
needed to choose a layout.

## Export storage and logical rows

The writer buffers steps and writes `grid_part_000001.csv.gz`, then successively numbered
gzip CSV files with a header in each. It appends part names and physical row counts to
`manifest.jsonl`. Use a fresh run directory. Reopening checks mode and column agreement,
but the writer's part counter starts at zero on each instance. Stage 3 reads gzip parts in
filename order and falls back to sorted `grid_part_*.csv` only when there are no gzip parts.
The merge CLI requires gzip. Gzip compression and rounding-mode compression are independent.

Each optimizer row describes one candidate. Its required fields are `dataset_index`, `ts`,
`model`, `rounding_id`, `pred`, `rounded`, `true`, `hit`, and `abs_err`. The current writer
also writes `run_id`, `step_num`, `step_label`, `step_date`, `window_rounds`, `index_mode`,
and `export_mode`. Merge requires the first six of these seven provenance fields.
Each shard must carry its consumer's required fields. The optimizer retains extra columns
in input order, including optional provenance. Integer fields (indices, IDs, rounded value,
truth, hit, step and window) must be finite whole numbers. Prediction and absolute error
are finite floats. Series, model, date, label, run and mode fields use pandas string
conversion. Truth must satisfy the series domain. Predictions and rounded predictions can
lie outside that domain.

| Layout | How the reader reconstructs candidates |
| --- | --- |
| Plain 1.1, Boolean `dedupe: false` | Keep each stored row and its order. Sparse cells are allowed. |
| Compressed 1.1, Boolean `dedupe: true` | Each row stores a distinct rounded value and a comma-separated `rounding_ids` list. Its singular ID is the minimum of the listed IDs. Expand one row per listed ID, drop the list, retain cell order by first appearance, and sort IDs within each cell. |
| Historical 1.1 without the flag | Expand surviving lists. Without lists, require each present (dataset_index, ts, model) cell to contain IDs 1 through 7 exactly once, across all parts. |
| Export 0 | Expand lists if present. Otherwise retain all stored rows, including sparse cells. |

The flag, declared list column and actual shard headers must agree. All shards must agree
on the presence of the list. An old 1.1 cell containing only six modes and no list cannot
identify the seventh candidate. Re-export from the historical source inputs. Assigning the
missing ID to a surviving prediction changes candidate multiplicity and score features.

## Merged databases

Replace starts with the named exports. Append reads the destination database first, then
the named exports. Each source contributes logical rows after list expansion. The database
retains the fifteen required fields in CLI order followed by the sorted intersection of
optional fields. Overlap uses `(dataset_index, ts, model, rounding_id, rounded)`. The first
source supplies provenance for an identical key. The truth must agree for each draw and
series, the hit must agree for matching keys, and prediction and absolute error must agree
within 1e-9. A disagreement refuses the merge.

The CLI stages gzip parts, schema, manifest and provenance in a temporary sibling
directory before publishing. Input validation failures release the working-directory
lock and discard the temporary output. Correct the input and repeat the same command.
The lock is under `Output/Reports/Exports` relative to the process working directory,
including when the destination is explicit.

Append initializes a missing destination from the named exports. An existing destination
must carry db-1.0 metadata and contain readable gzip shards.

Stage 3 and append warn on every db-1.0 read because the database alone cannot prove
candidate completeness. They continue using the stored identities. Older db-1.0 merges
could keep a list in an all-compressed merge, or lose it when
intersecting compressed and plain inputs. A stored list can be expanded. A surviving
singular ID alone gives no evidence of any additional IDs. For proof of historical
completeness, rebuild from the original exports. Source overlap may already supply all
identities, so a missing list alone cannot establish loss.
