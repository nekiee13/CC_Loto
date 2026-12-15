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

**Hits over time** shows one line per model, grouped by family. Choose a timeline window and a position on **Insights**. The default uses the last 50 events and pools all available positions. Each point includes the displayed event. With a saved plan the window counts planned events. Older grids can supply only recorded events, which may have nonconsecutive IDs. The table shows how many events and eligible observations contributed. Early windows are marked **Partial**. A window larger than the run uses the available history.

The hit rate divides half-up hits by eligible model/position observations in the window. A separate panel divides near misses by that same count. Hits, near misses and verified misses are eligible. Failed, skipped, absent and incomplete cells supply no outcome. A zero rate has a positive denominator; a gap has none. For example, three hits followed by three misses give trailing three-event hit rates of 100%, 67%, 33% and 0% from the last hit onwards. A model can stop returning forecasts before the older observations have rolled out of its window. Use **Did the run work?** to see where this happened.

Choose a single position to investigate a shift in the pooled rate. If a star position drops out, the mix of eligible positions changes. Rates also fluctuate by chance. These panels show no chance comparison and provide no basis for selecting a model or a rounding.

Select **Saved summary** for an ordinary run. A saved walk-forward fold covers its own train and evaluation events. Permutation arms have no observed timeline. For an older run without saved coverage, select **StatGrid**, then the run directory. The page loads the grid when selected and keeps its snapshot until **Reload selected grid**. The report identifies the independent grid source. To generate the same report from the command line, substitute the run name found under the configured `Reports/Exports/StatGrid`:

```powershell
python -m dynamix.insights_report --grid synthetic-legacy --window 3 --position TS_1
```

The window and position apply to the timeline in both views. The export path distinguishes the selected source and settings. In native Windows synthetic checks, loading and classifying 125,440 expanded legacy rows took 2.002 s. For a saved summary of 400 events, eight models and seven positions, Streamlit AppTest navigation and server rendering took 1.008 s. The offline report with coverage and ten timeline panels was 7,139,123 bytes.

## 7. Backtest coverage

Open **Did the run work?** and follow a model and position across the events. The table puts the same events down the first column. In both views, **Hit** means the half-up prediction matched. **Near miss** means half-up missed and another saved rounding of that prediction matched. For example, 4.5 rounds half-up to 5. If 4 was drawn and the saved floor was 4, the cell counts once as a near miss. **Miss** requires all seven saved rounding rules. **Incomplete** means the available rows cannot settle the result. A lead for one rounding in a descriptive chart does not select a rounding for future draws.

**Failed** identifies a recorded error for that event, model and position. **Skipped** identifies a selected model disabled for the export. **Absent** means the cell has no forecast or recorded explanation. A stripe of absent cells shows when results stopped appearing. Older grids can establish only the events, models and positions still present. The map labels this partial scope. A historical summary saved before coverage was recorded displays an unavailable message. A new summary carries its own chart values, so replacing the current export does not alter a selected historical report.

Statistics checkpoints record the raw input digest, a digest of the ordered parsed observations, row count and covered steps for each training segment. Resume distinguishes identical input, added draws, corrected earlier history, and older segments of unknown origin. A formatting-only change can preserve the same parsed history. **Mixed draw data** means a checkpoint carried earlier results forward after a correction. Resume continues. With a full rebuild, recomputed grid rows identify the file used to recompute them. The file comparison at the top of Insights refers to the source of the exported grid. If an optimizer checkpoint lacks matching coverage evidence, the saved scores remain available with a coverage explanation.

In the Windows synthetic size check, 400 events × 8 models × 7 positions displayed all 22,400 cells. Streamlit AppTest took 0.685 seconds for navigation and server-side rendering. The corresponding self-contained HTML was 5,656,455 bytes. Browser painting and network transfer are outside that timing.

## 8. Reading the views together

Start with coverage to locate gaps, then check supporting counts in the rolling timeline. Use the positional views to locate empirical departures, the equity path to locate returns, and the permutation distribution to read the observed edge against shuffled comparisons. U1 verdicts, U6 recommendations, U14 instrument status, U15 fairness conclusions and U16 p-values retain their own evidence and decision rules.
