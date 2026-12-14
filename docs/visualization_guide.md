# Visualization Guide

Open **Insights**, choose a saved optimizer run, and check its summary filename and SHA-256. The fingerprint identifies the exact summary bytes. When the run records a comparable raw-input digest, Insights also reports whether the configured draw file matches. Historical summaries can have unknown input provenance.

Choose **Generate offline report** to save the selected view as a single HTML file under the configured `OUTPUT_REPORTS_DIR/Insights` (normally `Output/Reports/Insights`). The command-line action accepts the ordinary summary you select, including a historical summary:

```powershell
python -m dynamix.insights_report Output/Reports/Optimization/summary_current.json
```

The command prints the report path. Open that file in a browser. Each chart shares its section with a table of plotted values and an evidence label. A dash represents a missing value. The report filename includes the summary digest so reports for different runs can coexist. Generating it again for the same summary refreshes that report. A run with no available sections still has an identifiable report.

## 1. What the summaries leave open

A total combines results across draws. A value for the whole run can hide when predictions stopped, when a hit rate changed, which sorted position departed from its expected distribution, or how much one draw contributed to net EUR.

## 2. Reading a chart and its table

Select the run first. Within a section, match the chart's draw, position, strategy or bin to the same key in the adjacent table. Read the units and supporting counts. The following sections describe the five U19 views. The foundation displays available sections as they are implemented.

## 3. Equity and the pointwise random band

Follow cumulative winnings minus ticket costs in EVAL order. A portfolio gaining EUR 10 on each of four draws and one gaining EUR 40 only on the last draw both finish at EUR 40. Their paths show different concentrations of returns.

The random comparison uses equal-budget portfolios evaluated against the same outcomes. At each draw the lower and upper boundaries are the fifth and ninety-fifth percentiles of the random portfolios' cumulative net EUR at that step. This describes the central 90% pointwise range. A crossing, including a sustained crossing, has no calibrated sequential significance level. Final totals across seeds alone cannot identify earlier boundaries.

## 4. Observed and fair positional distributions

TS_1 through TS_5 hold the sorted main balls. TS_6 and TS_7 hold the sorted stars. The exact fair law for each position depends on its rank, pool size and number drawn. Compare empirical proportions with those probabilities within the same stratum. A raw inclusion count answers how often a ball appeared anywhere in its pool.

Inspect each star era separately under the U15 date-confirmation policy. Unconfirmed dates or invalid stars can leave a star panel unavailable while the main positions still have evidence. Inspecting many balls and positions creates many opportunities to see a gap by chance. U15 records the adjusted fairness results.

## 5. The permutation distribution

U16 keeps fixed forecasts and reassigns complete draw outcomes within TRAIN and within EVAL separately. It reruns the optimizer for each assignment. The histogram locates the ordinary strategy's observed edge in EUR among the valid shuffled edges. Its shape shows clustering and tails.

Read the valid and planned replicate counts. The upper tail includes ties at the unrounded observed edge. For a complete control the reported p-value adds one to the upper-tail count and one to the planned replicate count before division. A partial control retains its reasons.

## 6. Rolling positional hits

A trailing event window can reveal changes hidden by a whole-run hit rate. Read both hits and eligible observations. A zero with observations records measured misses. A window with no eligible observations has no measured rate. Use coverage to investigate missing observations.

## 7. Backtest coverage

Read down the ordered events for one model and series. A recorded miss means the model produced an eligible forecast. An absent row means the surviving evidence has no observation at that cell. A matched error or skip record can explain a specific gap. An empty stripe alone cannot establish the cause. Historical rows can also leave the selected model set or complete event schedule unknown.

## 8. Reading the views together

Start with coverage to locate gaps, then check supporting counts in the rolling timeline. Use the positional views to locate empirical departures, the equity path to locate returns, and the permutation distribution to read the observed edge against shuffled comparisons. U1 verdicts, U6 recommendations, U14 instrument status, U15 fairness conclusions and U16 p-values retain their own evidence and decision rules.
