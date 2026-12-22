# User Manual — DynaMix Lottery Forecasting

This guide shows you how to use the app. You do not need to be a coder.
Follow the steps in order. Copy each command and run it.

---

## Offline synthetic workflow

Follow **Try it without real data** in the root README from a fresh PowerShell session.
The base installation provides `naive-last` and `naive-freq`. Run
`python -m dynamix.entrypoints.run_cli --list-models` for the names and use
`DYNAMIX_MODELS=naive` to select both. The health JSON lists them under
`built_in_models`. Its forecast capability and deep probe results still describe
the optional model families. The Stage 1 table and Stage 2 grid each derive from the
configured draw history. Stage 3 consumes the grid identified by the demo command.

### Checking a synthetic detector experiment

From an empty working directory, this command writes 200 dated draws to a new file.
Ball 7 appears in 13% of draws on average. A fair main ball appears in 10%.
Each of the other 49 main balls shares the remaining four or five places equally.
The two star positions come from a separate uniform sample.

```powershell
python -m dynamix.demo --output synthetic-ball7.csv --draws 200 --seed 14 --ball 7 --weight 1.3
```

Choose any main ball from 1 through 50. Weight zero excludes it, one reproduces
the fair demo, and ten includes it in every draw. Each ticket pays for matches
in sorted positions. Even a ball that always appears can contribute only one
such match. The [detector power report](detector_power.md) gives the measured
economic verdict and the exact command to replay each pilot arm.

To reproduce the held-out truth check in the report, copy the planted pilot's
CSV to a fresh run and replace its last row with
`18/07/2000,1,35,43,46,50,4,5`. Keep the original seed, TRAIN and EVAL indices,
and regenerate the grid before optimizing. The final greedy ticket stays
`1-8-19-46-49-2-7`, while its positional hits change from one to two.

Python callers can use `dynamix.demo.generate(path, draws, seed, ball=7, weight=1.3)`
with a built-in Python integer for the ball and a finite built-in integer or
float for the multiplier. Convert NumPy scalars before calling.

The detector caption on Optimize & Score describes a synthetic suite and its
tested profile. Its last-pass date requires recorded evidence for both fair and
planted histories. Historical summaries retain the evidence available when they
were written. Check the installed evidence offline with
`python -m dynamix.detector_status`. The portfolio ECE on each scoreboard row
still describes the agreement between predicted and observed portfolio success.
Synthetic results provide no evidence of predictive efficacy on a genuine lottery.

After any installed product source changes, run
`python -m dynamix.detector_calibration --pair --directory synthetic-pair-recheck`
from a temporary working directory in the base installation. Choose a directory
that does not yet exist. The command records the source manifest, environment,
history and grid fingerprints, elapsed times, and both ordinary rows in
`synthetic-pair-recheck/pair.json`. Check the accompanying stage logs and
diagnostics before submitting that file for review as the replacement for
`src/dynamix/calibration_evidence/pair.json`. The power report packaged beside it
must match the report digest in the record. A changed detector also needs a
fresh power sweep to update the report. Record a completed plant miss even
when the suite has no last-pass date.

### Testing draw frequencies

The reference assumes independent draws of five main balls from 1–50.
The star pool changed from 2/10 to 2/12 on 25 March 2022. Each era has separate
position and ball tests and requires accurate draw dates. Star results are off
by default. After verifying the dates, add `--verified-star-dates` or select
**I confirm the draw dates are correct. Include star results.** on the Reports
page. An impossible star makes that era unavailable. Check the dates and star
numbers. The report still evaluates the main pool and any valid star era.
[Operator rules](https://www.lotto.de/eurojackpot/produktaenderung-2022)

To reproduce the planted example in an empty folder
using the installed package, run

```powershell
python -m dynamix.demo --output planted.csv --draws 200 --seed 14001 --ball 1 --weight 10
python -m dynamix.fairness --input planted.csv --output fairness.json
```

In **Reports → Draw fairness**, enter the same CSV and select **Analyze these
draws under the stated rules**. You can attach the JSON to verify its contents
against that input. Use the position selector to inspect every observed and
expected count. Main ball 1 and star 1 have separate rows.

In this example main ball 1 occurred **200 times**, with **20 expected**. Its
exact two-sided binomial p-value was **1.0 × 10⁻²⁰⁰**, or **8.1 × 10⁻¹⁹⁹** after
Holm correction across 81 tests. The family contains 55 main tests, 12 earlier
star tests and 14 later star tests. Unavailable tests retain their slots with a
value of one for adjustment only. Their rows display no p-value. This identifies
the planted excess under the stated draw assumptions. For each sorted position,
the program compares observed counts to the order-statistic probabilities using
a Pearson discrepancy. It simulates 9,999 multinomial count vectors per
position at seed 15004. The upper tail includes ties, and adding one to both
the exceedance count and replicate count gives resolution 0.0001. The report
retains each raw p-value and its adjusted value. Adjusted values at or below
0.05 flag deviations. A result above the threshold leaves the data consistent
with that marginal test. These tests do not establish temporal independence.

On the same planted history the accepted U14 one-ticket greedy strategy
earned −€28 net over 24 held-out draws. U1's random-ticket comparison earned
−€38 at the same €48 cost. The €10 difference had a paired 95% interval from
−€20 to €50 and the economic verdict was `NO_EDGE`. Frequency evidence
identifies an overrepresented number. The economic verdict concerns the
strategy's held-out advantage over the U1 control.

### Running the analytic point forecast

Set `DYNAMIX_MODELS=analytic` for the analytic family alone, `naive-analytic`
for naive plus analytic, or `mixed-analytic` to include the legacy families.
`DYNAMIX_ANALYTIC_SUMMARY=mode` chooses the lowest most probable ball for each
position. `mean` chooses the expected value. In PowerShell, for example,

```powershell
$env:DYNAMIX_DATA_FILE = (Resolve-Path planted.csv).Path
$env:DYNAMIX_MODELS = "analytic"
$env:DYNAMIX_ANALYTIC_SUMMARY = "mean"
dynamix-cli --horizon 2
```

The middle main position has mean 25.5 and tied modes 25 and 26. The mean
minimizes expected squared error, either mode maximizes the probability of a
positional hit, and a median minimizes expected absolute error. StatGrid keeps
25.5 in `pred`; each rounding variant records its own integer and hit, while
`abs_err` uses the raw prediction. The grid's model name records the summary
as `analytic-mean` or `analytic-mode`.
Forecast with the same analytic selection used to fit the optimizer. A merged
grid containing both summaries cannot match a single next-draw selection.

### Reading the analytic reference

When the grid includes analytic forecasts, **Analytic reference** shows an
additional portfolio constructed solely from the current 5/50 and 2/12 rules.
For each new ticket it maximizes the sum of the seven positional hit
probabilities, subject to strict within-pool ordering and the configured
positional overlap limit with every previously chosen ticket. Equal scores
use ascending ticket order. The same distinct tickets play each EVAL draw.
The point-summary choice affects model forecasts; the rule-only portfolio uses
the whole positional distribution. Both pages offer one to five tickets per
draw, default five. Forecast attachment requires the saved run's budget.

The scoreboard reports a descriptive net-EUR difference for complete matched
draws and stakes. If a budget cannot be filled or exposure differs, the
comparison is unavailable. The analytic row measures what the game structure
alone can achieve. To bound search time, the reference supports up to ten
tickets per draw, or five when overlap is zero. Larger CLI budgets still run
the selected strategies and mark the reference unavailable.
The naive row provides a historical baseline, and the U1
random-ticket row supplies the economic edge comparator. U16 separately tests
forecast alignment. Realized profits can appear in any order. Under the default
positional paytable the first analytic ticket has expected gross payout about
€0.306 on a €2 stake under fair draws. An advantage over random tickets can
therefore arise from sorted positions alone.

In a synthetic example (200 fair draws, seed 15005, mode plus naive, warmup
168), greedy and the analytic reference each spent €80 on 40 tickets over
the same eight EVAL draws. Greedy netted −€50 and the analytic reference broke
even. Greedy's observed difference was −€50. Its U1 edge against the original
random-ticket control was +€30, with verdict `NO_EDGE`. Reproduce the comparison
in a temporary folder with `DYNAMIX_MODELS=naive-analytic` and
`DYNAMIX_ANALYTIC_SUMMARY=mode`, point `DYNAMIX_DATA_FILE` at the synthetic
CSV and `DYNAMIX_OUTPUT_DIR` at the folder's `Output` directory, then run

```powershell
python -m dynamix.demo --output synthetic.csv --draws 200 --seed 15005
python -m dynamix.stat --warmup 168 --workers 2
python -m dynamix.entrypoints.orchestrator --action optimize --run-id latest --train-end-step 24 --eval-start-step 25 --optimizer greedy --max-tickets 5 --baseline-seeds 3 --seed 17 --quiet
```

### Reading the naive-only greedy control

In the summary scoreboard, `naive_greedy` fits a separate greedy selector on TRAIN
using only available `naive-last` and `naive-freq` candidates. On EVAL it uses the
same shortlist, beam, ticket limit, price and payout schedule as ordinary greedy.
Each ticket earns the payout for its own number of matching positions. The control
records the selected tickets, hits, cost, gross and net for every evaluated draw.
Check `settings` for the run seed and the frequency forecast seed. A null frequency
seed means it was unavailable in the source metadata or the run omitted frequency.

For full greedy, a higher observed net means its candidate pool earned more than
the restricted pool on those draws at equal cost. A tie means equal net. A lower
net means the restricted pool earned more. For another optimizer, the comparison
also reflects the different selection strategy. These are sample outcomes. U1's
edge, intervals and calibration still refer to the strategy and its random control.
Only eligible optimizer strategies can receive a U6 recommendation.

A missing positional candidate on any required draw or insufficient restricted
TRAIN labels makes the control unavailable. If it can buy fewer distinct tickets
than requested, its actual economics are shown with underfilled exposure. Relative
net is available only for identical EVAL draws with full matched exposure. Seven
rounding modes predicting the same numbers do not buy seven tickets. Historical
grids without naive rows retain their ordinary scoreboard.

## 1. What this app does

The app looks at past lottery draws. It learns from them. Then it guesses the
next draw. It gives you up to 5 "tickets" to play.

It works in three parts:

1. **Read the data.** It reads your file of past draws.
2. **Train.** It studies the whole history. This is the slow part.
3. **Forecast.** It makes a guess for the next draw.

You run "train" once in a while. You run "forecast" often.

> **Note:** No tool can truly predict the lottery. This app finds patterns for
> fun and study. Play safe. Never bet money you cannot lose.

### Reading the Optimize & Score verdict

Start with **net EUR**, the strategy’s total winnings minus ticket costs on the
evaluated draws (EVAL). **Edge EUR** subtracts the net of one random control,
identified by the run’s seed. Earning €8 against a control that lost €8 gives
an edge of €16. Losing €3 against a control that lost €8 gives a positive
edge of €5 while leaving you €3 out of pocket.

**Could the strategy beat random tickets on fair draws?** Yes. The app scores
matches by position after sorting the balls. A small number occurs more often
in the first main-ball position than in the last. A strategy that favors common
values in each position can earn more than the random tickets even when every
draw is independent. In 100 fair synthetic histories, greedy received
`ROBUST_EDGE` three times and lost money in all 100. Read the verdict as a
comparison of the tickets played. Use net EUR to see what they actually earned.

**Did the forecasts line up with the right draws?** Run the permutation control
from the command line using the command in [Permutation control on a fixed StatGrid](#permutation-control-on-a-fixed-statgrid).
Optimize & Score then displays the matching result in the `permutation_p` column.
The test keeps the forecasts at their original events and
shuffles complete draw outcomes within TRAIN and EVAL separately. It then
refits and scores the same strategy. A small `permutation_p` means few shuffled
runs achieved an edge at least as large as the observed one, counting ties.
That is evidence about alignment on this saved grid. Forecasts for future
draws require their own evaluation.

The scoreboard estimates uncertainty by resampling whole evaluated draws. It
samples as many draws as the strategy evaluated, with replacement, 2,000 times.
Each draw carries its portfolio profit and its success at the hit threshold
used on that draw. An evaluated draw with zero tickets counts in the success
rate. A skipped draw is outside the denominator. The displayed limits use
the 2.5th and 97.5th percentiles, widened when necessary to include the
observed result. The random control samples tickets from TRAIN position pools and scores them
on the same EVAL draws as the strategy. Each edge resample uses the strategy profit minus
control profit paired by draw ID. All percentile seeds use those same EVAL outcomes.
Historical summaries without comparator version `train-pool-same-eval-paired-v2` used
simulated control draws and a fixed control total. Their edge values have a different reference.
For a permutation test each control portfolio is scored on the reassigned EVAL truth for its arm.

The separate baseline distribution shows how control results vary with luck.
Its 5th, 50th and 95th percentiles are total net EUR across control seeds.
The strategy’s percentile gives full credit for a lower control total and
half credit for a tie. Against controls of −€10, −€10 and −€5, a strategy at
−€10 ranks at 33⅓%. If the strategy skips a planned draw or plays a different
number of tickets on any draw, the scoreboard retains the arithmetic comparison,
withholds the rank and labels the evidence **UNCERTAIN**.

Read the following rules in order, using the unrounded values.

| Verdict | What the evidence supports |
|---|---|
| **UNCERTAIN** | The exposure differs or is unknown, the edge interval is missing or invalid, or the strategy evaluated fewer than two draws. |
| **NO_EDGE** | With comparable exposure, the interval reaches zero, crosses zero or lies entirely below it. An observed edge of +€2 with limits of −€1 and +€5 meets this rule. |
| **UNCERTAIN** | The interval is strictly positive, but there are fewer than 10 evaluated draws, its width is zero, its width exceeds €1 per evaluated draw, or calibration is unavailable. |
| **WEAK_EDGE** | The positive interval meets the draw-count and width rules, but the strategy’s calibration error exceeds 0.10. |
| **ROBUST_EDGE** | The positive interval meets those rules and calibration error is at most 0.10. This label describes evidence on EVAL. |

Calibration error (`qany_ece`) measures how closely predicted portfolio
success rates match observed rates within probability groups. A value of 0.10
means a weighted average gap of ten percentage points. At 10 comparable
draws, a +€1 to +€11 interval meets the width limit exactly. An error of 0.10
gives **ROBUST_EDGE** and 0.11 gives **WEAK_EDGE**. A high baseline percentile
alone cannot earn either label.

A single draw always gives the same result when resampled. If every draw loses
the same stake and none wins a prize, both ends of the interval also coincide.
A single large prize can make the interval wide because some resamples include
that draw several times and others miss it. A short history cannot show the
effect of a prize it never contained. Its nominal 95% interval can therefore
understate the uncertainty in future results.

### Permutation control on a fixed StatGrid

From the working directory containing the StatGrid export, run the ordinary
optimize command first to create its scoreboard. Repeat the same command with
the control options. For the six-event synthetic alignment fixture the tested
control command is

```console
dynamix-opt --run-id synthetic-u16-alignment --optimizer greedy --train-end-step 3 --max-tickets 1 --beam 8 --baseline-seeds 3 --seed 123 --control permutation --control-seed 410 --control-replicates 9
```

For each configured strategy, the optimizer refits on TRAIN and scores EVAL using
the original forecasts, settings, ticket budget and random-ticket seed. It first
measures the observed edge in EUR, then independently shuffles complete
seven-position outcomes among TRAIN events and among EVAL events. This asks how
often the same optimizer matches or exceeds its observed edge when draw assignments
are exchangeable within each partition. Forecasts can still encode the original
history. A small upper-tail p-value indicates an unusual alignment under that
assumption. It cannot establish future profitability or isolate the forecasting
model's contribution.

The default is nine Monte Carlo shuffles. Identities, repeated assignments,
duplicate outcomes and ties count. The one-sided p-value is (1 + the number
of shuffled edges at least as large as observed) / (1 + shuffles). Nine shuffles
give a minimum of 0.10. Set `--control-replicates 99` for 0.01 resolution.
In the constructed fixture, greedy's observed edge was €3,000,000. All nine
comparisons were valid and two tied the observation. The p-value was 3/10 =
0.30. On 13 December 2026 the Windows command took 12.33 seconds including startup, with 3.52
seconds spent running and publishing the control after loading the grid.
Runtime depends on grid size, strategy and machine.

The completed `control_*.json` in the Optimization directory contains each
strategy's edges, mapping and seed provenance, counts and reasons. A failed
fit, missing strategy, invalid draw or underfilled portfolio makes the affected
strategy's headline unavailable. Optimize & Score displays the matching p-value
beside the random-ticket baseline percentile. If several controls match, the
page shows the newest and gives its master seed and the number of matching
runs. Choose the seed and shuffle count before looking at the results.
The control requires a fixed split and rejects walk-forward validation.
Historical summaries without a
matching identity show a blank. Control invocations start fresh and write
their intermediate artifacts under `Permutation/`. The p-values apply to
individual prespecified strategies. Choosing the largest edge afterwards
requires a different comparison.

### Walk-forward evaluation

Single-split and walk-forward scoring now hide realized candidate errors when
choosing tickets. The fitted probability model also excludes absolute-error
and error-rank features. This changes forecast probabilities as well as backtest
scores. Candidates tied on probability are ordered by forecast-time candidate
values and identifiers. Earlier scoreboards used realized errors, which could favor
winning tickets. Recomputing a historical run may lower its score. Existing
reports remain readable as legacy scoreboards. Forecast can attach to an old
single-split checkpoint. To replace a backtest that already scored draws under
the old policy, start a fresh optimize run with `--resume none`.

Use **Optimize & Score → Advanced settings → Evaluation → walk-forward** to score
several successive groups of draws from an existing StatGrid. You can also run
the optimizer directly.

```console
python orchestrator.py --action optimize --validation walk-forward --run-id latest --fold-train-size 20 --fold-eval-size 5
```

Each fold trains on 20 unique draws and evaluates the next 5. The next fold moves
both windows forward by 5 draws, so its training data can include outcomes already
observed in the preceding fold. Gaps in draw IDs are allowed. Each draw counts
once, regardless of its number of candidates. A trailing group smaller than 5
is listed under `dropped_tail`. The command reports an error if no complete fold
fits. Both sizes must be positive integers. A TRAIN window must also supply
enough positive and negative candidate labels for the calibrated model.

Use the two fold sizes on their own. The usual single-split fraction of 0.8 is
implicit only for single-split runs. Explicit fractions, slice modes, TRAIN/EVAL
bounds and `--opt-run-id` conflict with walk-forward. Forecast takes a single
training slice. Omit `--resume` or specify `--resume none`; every invocation
starts all folds again. A state file, run directory or `latest` resume target
is refused before the optimizer opens any state or output.

Each fold starts with fresh strategy state. When selecting tickets the optimizer
uses the predicted values and hides the draw's truth, hit and absolute error.
It then reveals the outcome to score the tickets. A bandit can use this reward
on its next draw. The optional evolutionary strategy searches on TRAIN, freezes
its winning settings and scores them once on EVAL. Its training fitness measures
performance on the data used to choose those settings. `--optimizer all` runs
greedy, MILP and bandit. Select `--optimizer evo` for the genetic search.

The completed report appears under **Walk-forward evaluation** beside the
single-split scoreboard. Look in `Output/Reports/Optimization` for the matching
`walkforward_summary_*.json` and CSV. CSV has one row for each numbered fold
and strategy, sorted by fold and then strategy. The chart plots each measured
edge in total euros. Blank numeric cells indicate unavailable evidence. The
fold summary paths in JSON are relative to the Optimization directory and lead
to the diagnostics, calibration and per-draw tickets. An interrupted or failed
run leaves private files under `WalkForward/<invocation>/`; only a completed
run publishes a discoverable summary. The previous completed report stays visible.

Read each fold using the U1 scoreboard rules above. Only complete, matched
ticket exposure with a valid finite edge enters the cross-fold statistics.
Skipped draws and unequal stakes can leave a visible arithmetic edge with an
exclusion reason. The table counts planned folds, folds with observed edges
and folds included in the calculation. Mean, median, minimum, maximum and
population standard deviation describe those included fold totals, with equal
weight per fold. Edges of −€2 and +€6 give a mean of +€2 and a standard
deviation of €4. A single included fold has zero dispersion; with none, all
five measures are blank. Confidence intervals belong to individual folds.
Adjacent folds may share training history.

### Reading a historical strategy recommendation

The walk-forward report compares only the strategies evaluated in that run.
It names the highest-scoring strategy that passes all three checks. An exact
tie names every passing leader. Display rounding can hide small differences.
“No strategy recommended” means no candidate passed every check. An older
report can predate this evaluation. A single split or one planned fold has
insufficient evidence for a cross-fold recommendation.

* **Positive intervals.** More than half of all planned folds must have a
  strictly positive lower edge bound, at least ten draws, and a nonzero
  interval width within the configured limit. Two qualifying folds out of
  five do not pass. Each fold uses its original seed's random control.
* **Calibration.** Every fold must have measured portfolio calibration.
  The equally weighted mean of the strategy's fold ECE values must be at
  most the run's ECE limit (default 0.10). Each draw uses the hit threshold
  chosen for that portfolio, including a bandit's selected arm.
* **Stability.** Each strategy needs valid, matched economics and measured
  calibration on every planned fold, with at least two folds. Divide each
  fold's total edge by its draw count and by €1 per draw to obtain x.
  Convert x to x/(1+|x|). The dimensionless score is the mean of these
  bounded values minus half their population standard deviation minus mean
  fold ECE. It must exceed zero. This rewards steady historical gains and
  limits the influence of a single jackpot. At +€4 per ten draws in every
  fold and ECE 0.05, the score is about 0.236.

Compare scores within the same run because stake and ticket count affect the
edge. JSON includes fold-level inputs, exclusions, score components, gates
and formula version. The fold table and CSV retain edge in total EUR.
A historical recommendation can lose money. Forecast uses its configured portfolio.

### Checking how much the strategy seed matters

In Optimize & Score, open Advanced settings and enable **Check strategy seed
sensitivity**, or add `--seed-check N` to an optimize command. For example,
`--optimizer bandit --seed 123 --seed-check 3` checks 123, 124 and 125.
N is the total number of seeds, from 2 through 32. The entire sequence must
fit unsigned 32-bit integers. Omit the option for the ordinary evaluation.
The option works on single-split and walk-forward optimize. Forecast rejects
it. Direct Python callers use `OptConfig(seed_check=3)`.

The check varies only bandit's arm sampling or evolutionary's TRAIN search.
Each replay starts with fresh strategy state and shares the same grid, fit,
draws, ticket budget, economics, original random control and bootstrap seed.
Greedy and MILP (including its greedy fallback) are marked inapplicable.
Select evo explicitly to check it. For a single-split resume, the check
verifies the primary seed and reproduces cached primary selections before
including them. Walk-forward continues to require a fresh run.

For each seed the report sums strategy net EUR over all evaluated draws.
It gives population variance in EUR² and population standard deviation
divided by the evaluated draw count in EUR/draw. Above €0.05/draw it flags
**SEED_SENSITIVE**. Across 80 draws, seed totals of −€2 and +€6 give
16 EUR² variance and €4 standard deviation. At exactly €0.05/draw, the
result is at the cutoff and remains unflagged. A large swing can justify caution even
when every seed passes. Conversely, a seed can change a calibration decision
even with identical profits. The walk-forward report shows each seed's gate
results and any change from primary eligibility. Single-split and one-fold
reports lack a cross-fold eligibility comparison.

The check is advisory and measures dependence on the strategy's random
choices for this historical replay. It cannot establish skill or luck.
If a replica fails or its draw or ticket coverage differs, the primary
evaluation stays available. Inspect the failed seed and fold in JSON. The
run withholds dispersion across incomplete replicas. Retry the evaluation
with the same seeds to repeat the check.

---

## 2. Words to know

Here are the words this guide uses. They are simple.

- **Draw / round** — one lottery event. One row in your data file.
- **DATA.csv** — the file with all past draws. You keep it up to date.
- **Training** — the app reads all draws and learns from them. Slow.
- **StatGrid** — the notes the app saves after training. It reuses them later.
- **Forecast / projection** — the app's guess for the next draw. Fast.
- **Ticket** — one set of numbers to play. You get up to 5.
- **Run** — one saved job with its own folder and name.
- **Flag** — an extra word you add to a command, like `--horizon 5`. It
  changes how the command works.

---

## 3. Set up (do this once)

You need Python on your computer. Then install the app one time.

Open a terminal (CMD on Windows) in the app folder. Run:

```
pip install -e .
```

That is it. You are ready.

> Tip: If `python` does not work, try `py` instead. Both are fine.

> Don't like typing commands? There is a click-only app too. See section 12.

---

### Check whether this machine can forecast

Open the same environment you use for forecasting and run:

```bash
dynamix-health
dynamix-health --json
```

Both commands perform the same shallow check. They read the configured
CSV, validate its dates and seven draw columns, and test the output path. Use
`DYNAMIX_DATA_FILE` and `DYNAMIX_OUTPUT_DIR` to select the same paths as your
forecast. A configured missing file is reported even when another CSV exists in
the checkout.

An **installed** family has discoverable prerequisites. Its **unverified**
forecast capability means a model still needs to run.

A healthy report returns exit 0. A missing input file, missing core dependency
or unusable output path returns exit 2. In JSON mode, read the report even when
the exit code is nonzero. Its affected section identifies the next step.

A valid input with working core dependencies, writable output and zero runnable
models returns exit 0. The report says **degraded** and forecast capability
**unavailable**. An input rejected by the production loader returns exit 2 with
**fatal** health and **unavailable** forecast capability. This includes invalid
dates, missing series columns, out-of-range or fractional draw values, and
insufficient history for the default forecast.

Run `dynamix-health --deep` for one-step forecasts on synthetic history, or add
`--json` for machine-readable results. The command checks DynaMix, PCE, GRU,
LSTM, TCN, NBEATS, Transformer and TFT. It uses locally available source and
model files. Each family has a 60-second budget including startup and cleanup.
All six Darts models share one budget. The separate CUDA check has a 15-second
limit.

Read each model's outcome. **Available** means its adapter returned a finite
forecast of the expected shape. **Missing** identifies a prerequisite.
**Failed** includes the failure reason and next step. **Skipped** identifies
models that could not start before the worker stopped. If a family times out,
completed model results still appear. With valid input and a writable output
directory, a single successful model establishes forecast capability; a partial
model set reports degraded health. These checks measure execution only.

Use synthetic input when attaching a health report to a support request. Reports include dataset dimensions.

## 4. The big picture

Here is the loop you will follow:

```
Update DATA.csv  ->  Train (slow, rare)  ->  Forecast (fast, often)
        ^                                            |
        |                                            v
        +--------  add the new draw, forecast again  +
```

- You **train** rarely. Maybe once every six months. It is your choice.
- You **forecast** every time a new draw comes in.
- New data is added twice a week. So you forecast often.

---

## 5. Step by step

### Step 1 — Update the raw data

Your draws live in a file called `DATA.csv`. It sits in the app's main folder.

Open it with any text editor or Excel. Here is a synthetic format example:

```
Date,TS_1,TS_2,TS_3,TS_4,TS_5,TS_6,TS_7
01/01/2030,2,9,16,23,30,3,8
04/01/2030,4,11,18,25,32,2,7
```

- The first line is the header. Do not change it.
- Each line after is one draw.
- Keep draws in chronological order because loading stops at the first date earlier than the preceding draw and reports its row position (the first draw is position 0).
- The date format is day/month/year (like `30/05/2017`).
- `TS_1` to `TS_7` are the seven numbers of that draw.

To add a new draw, add one new line at the bottom. Then save the file.

Enter finite whole numbers within the inclusive historical limits for each column.

| Column | TS_1 | TS_2 | TS_3 | TS_4 | TS_5 | TS_6 | TS_7 |
|---|---|---|---|---|---|---|---|
| Historical limits | 1–46 | 2–47 | 3–48 | 4–49 | 5–50 | 1–11 | 2–12 |

Loading stops if a required column is missing, a date cannot be parsed, or a
draw contains a missing, fractional, infinite or out-of-range value. For a
bad ball, the local error identifies its column and processed row position,
counting from zero. Correct the source entry before running again.
The default event mode keeps separate draws that share a date.
Calendar mode keeps the last draw for each date and forward-fills gaps on the
daily index.

> New draws come twice a week. Add each one as it happens. The order of rows
> matters. Always add new draws to the bottom.

### Step 2 — Do a full training

Do this the first time. Then do it again once in a while (say, every six
months). There is no fixed rule. You decide when.

Full training has two commands. Run them in order.

**2a. Build the notes from all your draws.** This is the slow one.

```
python stat.py --statgrid-export full
```

The Reports page shows how often each model's raw next-step prediction fell
outside 1–50 for a main ball or 1–12 for a bonus ball. Each model and series
contributes at most one observation per training step. The reported rate is
the number outside the inclusive limits divided by the number of finite
predictions, before rounding. Missing and non-finite predictions are excluded.
With no finite observations the rate is unavailable. Training checkpoints
retain the counts across resumes. The report gives the first measured index
when earlier steps lack this diagnostic. Re-exporting does not add observations.

Reports warn when an individual model and series exceeds
`STATS_RANGE_WARNING_RATE` in `dynamix.constants` (default 0.10, or 10%).
Exactly 10% with the default produces no warning.

**2b. Train and test the ticket picker.** This checks how good it is.

```
python orchestrator.py --action optimize --run-id latest --optimizer all
```

When 2a finishes, it saves a StatGrid run. `--run-id latest` in 2b means "use
the newest one." You do not need to type the run's name.

> Step 2b is a good check, but it is optional for making tickets. Forecasting
> (Step 3) works after Step 2a alone.

### Step 3 — Make your first projection

Now ask the app for tickets for the next draw:

```
python orchestrator.py --action forecast --run-id latest
```

The app saves the answer in a file named `forecast.json`. Look in the `Output`
folder, under `Reports/Optimization/State/`. The file lists your tickets.

### Step 4 — Add the new draw

Wait for the real draw. Then open `DATA.csv`. Add the new draw as a new line at
the bottom. Save the file. (This is the same as Step 1.)

### Step 5 — Make a fresh projection

Now the app has one more draw to learn from. Fold it in, then forecast again.

**5a. Add the new draw to the notes.** This is fast. It only adds the new row.

```
python stat.py --resume latest --statgrid-export incremental
```

**5b. Forecast again.**

```
python orchestrator.py --action forecast --run-id latest
```

Your old guess used N draws. This new guess uses N+1 draws. More data usually
means a better guess.

### Step 6 — Repeat

Keep doing Step 4 and Step 5 each time a new draw comes.

Do a full training (Step 2) again only when you want a fresh start. Once every
six months is a fine habit. It is your call.

---

## 6. Command cheat sheet

Copy and paste these. They cover the whole loop.

| What you want | Command |
| --- | --- |
| Full training (slow, all draws) | `python stat.py --statgrid-export full` |
| Add a new draw to the notes | `python stat.py --resume latest --statgrid-export incremental` |
| Train and test the picker | `python orchestrator.py --action optimize --run-id latest --optimizer all` |
| Make tickets (forecast) | `python orchestrator.py --action forecast --run-id latest` |
| Read a training report | `python stat_report.py --checkpoint latest` |
| Forecast one series only | `python run_cli.py --target TS_1 --horizon 5` |

> These short names also work after install: `dynamix-stat`, `dynamix-opt`,
> `dynamix-report`, `dynamix-cli`. For example: `dynamix-opt --action forecast
> --run-id latest`.

---

## 7. All the options, explained

Flags are extra words you add to a command. Each one changes the result. You
can skip them all — the app has good defaults. Add them only if you want.

### Training tool — `stat.py`

| Flag | What it does | Default |
| --- | --- | --- |
| `--statgrid-export full` | Build the notes from every draw. Slow. | — |
| `--statgrid-export incremental` | Add only new draws. Fast. | incremental |
| `--statgrid-export none` | Train but save no grid. | — |
| `--resume latest` | Pick up the newest run and continue. | off |
| `--statgrid-dedupe` | Save the notes in a smaller way. Same result. | off |

Backtest resume accepts appended draws and CSV formatting changes that preserve
the parsed history. If past draws were corrected or removed, if a checkpoint
already mixes different draw histories, or if its draw history cannot be
verified, start a fresh run. Omit `--resume` on the command line, or clear
**Resume from** and choose **Run full training** on the Train page.
A refused resume names the checkpoint and leaves existing files untouched.
A fresh run keeps its checkpoints separate from older saves, even at the
same step. After a successful save, `--resume latest`, the Train page's
incremental run, and `stat_report.py --checkpoint latest` select the most
recently saved checkpoint, even if an older run reached a later step.
A numbered selection uses the newest save at that step. To select a
specific older checkpoint for reporting, give its full path.

Example — train from scratch and save a smaller grid:

```
python stat.py --statgrid-export full --statgrid-dedupe
```

### Ticket tool — `orchestrator.py`

This tool has two modes. Pick one with `--action`.

- `--action optimize` — train and test the picker on past draws.
- `--action forecast` — make tickets for the next draw.

Main flags:

| Flag | What it does | Default |
| --- | --- | --- |
| `--action optimize` / `--action forecast` | Choose the mode. | optimize |
| `--run-id latest` | Which training run to use. `latest` is newest. | latest |
| `--optimizer all` | Which pickers to run (see below). | all |
| `--max-tickets 5` | How many tickets to make. | 5 |
| `--seed 123` | Fix the "luck." Same seed gives the same result. | 123 |
| `--quiet` | Show less text on screen. | off |

The `--optimizer` choices:

- `all` — runs the three fast pickers: `greedy`, `milp`, `bandit`.
- `greedy` — a simple, fast picker.
- `milp` — a math-based picker (needs the extra `milp` install).
- `bandit` — a picker that learns which settings win.
- `evo` — a smart search that tries many settings. It is strong but **slow**.
  It is not in `all`. You must ask for it by name.

Example — run the slow, smart picker with more search power:

```
python orchestrator.py --action optimize --run-id latest --optimizer evo --evo-generations 25 --evo-pop-size 22
```

Fine-tuning flags (for advanced users):

| Flag | What it does | Default |
| --- | --- | --- |
| `--max-overlap-k 3` | How much tickets may share numbers. | 3 |
| `--shortlist-m 10` | How many top numbers to keep per position. | 10 |
| `--beam 200` | How wide the search looks. | 200 |
| `--hit-threshold 3` | How many correct numbers counts as a "win." | 3 |
| `--evo-generations 25` | How many rounds the `evo` search runs. | 25 |
| `--evo-pop-size 22` | How many settings `evo` tries each round. | 22 |
| `--cooc on` / `off` | Use number-pair patterns. | on |
| `--train-frac 0.8` | Share of draws used for learning. | 0.8 |

Example — make more tickets and stay quiet:

```
python orchestrator.py --action forecast --run-id latest --max-tickets 5 --quiet
```

### Report tool — `stat_report.py`

This tool prints a report from a saved training run.

| Flag | What it does | Default |
| --- | --- | --- |
| `--checkpoint latest` | Which run to read. Needed. | — |
| `--show-multihit` | Show every near-miss in detail. | off |
| `--max-per-hit 50` | Limit how many rows print per win level. | all |

Example:

```
python stat_report.py --checkpoint latest --show-multihit
```

### Single-series tool — `run_cli.py`

This tool forecasts just one number series. It is a quick peek.

| Flag | What it does | Default |
| --- | --- | --- |
| `--target TS_1` | Which series to forecast. Leave out for all. | all |
| `--horizon 5` | How many steps ahead to guess. | 1 |
| `--window 200` | How many past draws to learn from. | full |
| `--no-window` | Use the full history. | off |

Example:

```
python run_cli.py --target TS_3 --horizon 5
```

---

## 8. Where the app saves things

Everything lands in the `Output` folder. You do not need to open these files.
But here is where they are:

- **Training notes (StatGrid):** `Output/Reports/Exports/StatGrid/<run>/`
- **Your tickets (forecast.json):** `Output/Reports/Optimization/State/<run>/`
- **Reports and scores:** `Output/Reports/Optimization/`
- **Logs:** `Output/Logs/`

`<run>` is the name of a run, like a date-stamped folder. The training folder and
the tickets folder each get their own run name. So the two names will not match.
To find your newest tickets, just open the folder with the latest date.

### Backtest and optimizer run audits

Each accepted backtest or optimizer command creates an `audit.json` in
`Audits/<attempt-id>/` under the command's output folder. Backtests use
`DYNAMIX_OUTPUT_DIR` or the repository's `Output` folder by default. The
optimizer uses `Output` in the directory where you run the command, alongside
its other products. A retry or resume gets a new attempt ID. One
walk-forward command gets one audit across all folds. Help and usage errors
leave no audit. Audits are retained until you remove them.

The audit starts as `running`. A normal result or handled failure updates it,
including an interruption the command catches. A GUI Stop updates an unresolved
audit to `stopped` after the launcher confirms termination of the owned job.
A forced exit may leave `running` evidence or no readable record if it occurred
before the first write. An audit write problem emits a diagnostic and preserves
the underlying run outcome. A failed audit can have exit code zero when the
backtest reports a failure and returns normally.

The additive `schema_version` 1 keys cover the following fields.

| Keys | What they record |
| --- | --- |
| `attempt_id`, `command`, `arguments`, `logical_run_id` | The invocation, fixed safe options, and recognized run identity when available. |
| `started_utc`, `ended_utc`, `duration_seconds`, `stages` | UTC timestamps and elapsed monotonic seconds by stage. Fold stage durations are summed. |
| `status`, `exit_code`, `failure`, `warning_count` | Outcome and safe failure category, stage and exception type. Warning count covers warning-or-higher logging records received by the attempt's handlers in the command process. |
| `environment` | Python, OS, package version, Git revision or `unknown`, and allowlisted shallow installation metadata. |
| `draw_input`, `grid_input` | Draw input path, SHA-256 and shape when observed by the reader, or the consumed grid identity, digest and row count. The path is repository-relative or a basename for an external file. |
| `selected_families`, `observed_families`, `strategies`, `grid_rows`, `work_units` | Selected families and strategy names, families with forecast results or present in the consumed grid, row counts, and measured workload. Backtest workload counts completed steps including export replays. Optimizer workload counts fit rows and newly reported strategy evaluation rows across slices. |

Null fields represent unavailable measurements. A zero is an observed count.
Audit records exclude draw values, exception messages and log text.

Home and Reports show the latest backtest audit and the latest optimizer audit.
They use the start time in UTC, then the attempt ID if two starts tie. A newer
incomplete attempt can appear while an older attempt is still finishing. Each
displayed audit has a JSON download with the same data restrictions. An
optimizer run launched from a different working directory keeps its audit in
that directory and does not appear in these views.

Reports charts measured runtimes from `trends.csv` in the backtest output
folder. It combines audits in the same roots shown on Reports. The CSV has one
row per successful, failed or confirmed-stopped attempt, keyed by attempt ID.
Unresolved attempts remain in the audit history. An empty metric in the CSV
means the audit had no measurement. A run completion or a Reports refresh
rebuilds the CSV from retained terminal audits, including attempts missed
during an earlier interruption.

A slowdown warning uses the five most recent comparable successes that
finished before the displayed successful attempt started. Comparisons use
the same command, fresh or resumed mode, the same kind of work and a workload
within 10% of the displayed attempt. The warning appears when the runtime
exceeds twice the median, and shows the median and all five attempt IDs. If
fewer than five comparable attempts exist, no warning appears.

---

## 9. Common questions

**Which command makes my tickets?**
This one: `python orchestrator.py --action forecast --run-id latest`.

**How often do I train?**
Rarely. Maybe every six months. It is your choice.

**How often do I forecast?**
Often. Every time a new draw is added (twice a week).

**Do I need to type the run name?**
No. Use `--run-id latest`. It means "the newest run."

**My command is slow. Is that normal?**
Full training (`--statgrid-export full`) is slow. So is `--optimizer evo`.
This is normal.

**The `milp` picker fails. Why?**
It needs an extra part. Install it once with `pip install -e .[milp]`.

**Can I change where DATA.csv lives?**
Yes. Set `DYNAMIX_DATA_FILE` to the file path before you run a command.

---

## 10. Troubleshooting

Something went wrong? Find your problem below. Each one has a simple fix.

**"python" is not found.**
Your computer may use a different name. Try `py` instead of `python`. For
example: `py stat.py --statgrid-export full`.

**"No module named dynamix" (or a similar import error).**
You skipped the one-time setup. Run this once in the app folder:
`pip install -e .`.

**My tickets show "N/A" for every model.**
The smart model parts are not installed. The app still runs, but it has nothing
to guess with. Install the model parts, then try again. Ask your setup helper,
or see the install guide in the `docs` folder.

**A forecast number looks wrong — a `0`, a decimal, or too big.**
Forecast numbers are shown as whole numbers inside the valid range: `1`–`50`
for `TS_1` to `TS_5`, and `1`–`12` for `TS_6` and `TS_7`. The app rounds each
guess and keeps it in range, so you should never see a `0`, a decimal like
`7.83`, or a number above the limit. If an older run showed one of those,
update the app and run again.

**"No StatGrid runs found under: Output/Reports/Exports/StatGrid".**
You asked for a forecast before training. Do a full training first (Step 2).
Then forecast again.

**"Loaded grid is empty" or "Grid missing required columns".**
The training made no usable notes. This usually means the model parts are
missing, so training had nothing to save. Install the model parts, then run a
full training again: `python stat.py --statgrid-export full`.

**"Target TS_9 not in data" (or a name it does not know).**
You used a series name that does not exist. Valid names are `TS_1` through
`TS_7`. Check your spelling.

**"Data load error" or the app cannot read DATA.csv.**
Open `DATA.csv` and check it. The first line must be the header. Each row needs
eight values: a date and seven numbers. Use the date form day/month/year, like
`30/05/2017`. Remove any blank lines.

**The `milp` picker fails.**
It needs an extra part. Install it once: `pip install -e .[milp]`.

**"Resume refused: ... mismatch."**
You changed a setting or the data, then tried to continue an old run. The app
refuses this to keep results honest. Fix it one of two ways:
- Start fresh: run the command without `--resume`.
- Or put the old settings back, then resume again.

**The command is very slow.**
That can be normal. Full training and the `evo` picker take a long time. Let
them finish. Use `--quiet` to see less text.

**The picture app (GUI) will not open.**
It needs a screen toolkit called Tkinter. On Linux, install `python3-tk`. On
Windows and Mac it is usually already there.

Still stuck? Open the newest file in `Output/Logs/`. The last lines often say
what went wrong.

---

## 11. Quick daily routine

Once you have trained, your normal day looks like this:

1. A new draw happens.
2. Add it to `DATA.csv` (one new line, save).
3. Run: `python stat.py --resume latest --statgrid-export incremental`
4. Run: `python orchestrator.py --action forecast --run-id latest`
5. Open `forecast.json` in the `Output` folder to see your tickets.

That is the whole loop. Train again only when you choose to.

---

## 12. Prefer clicking? Use the GUI

Don't like typing commands? Use the app's window instead. It does the same steps.
You can use the commands, the window, or both. Your choice.

### Turn it on (once)

Install the window part one time:

```
pip install -e .[gui]
```

### Start the window

```
dynamix-gui
```

This opens the app in your web browser. Press `Ctrl+C` in the terminal that
started `dynamix-gui` to shut down the GUI server. On Windows, shutting down
that server ends its owned jobs. Closing a browser tab leaves those jobs running.

> There is also an older window app. Start it with `python gui.py`. The new
> browser app is easier, so use `dynamix-gui` if you can.

### What you see

On the left is a list of steps. Click a step to open it. The left side also shows
your status with small lights:

- **Draws** — how many draws you have.
- **Training** — done, or not yet.
- **Forecast** — ready, or not yet.
- **Models** — installed, or missing.
- **Device** — what does the math: **GPU** (fast) or **CPU**.

It also tells you your next step in plain words.

**About the device.** The app picks the device for you. If your computer has a
graphics card (GPU) and the models are installed, it uses the GPU. That is
faster. If not, it uses the CPU. You do not need to change anything. The Home
page shows which one is in use.

### Check this machine

Choose **Health** on the left. The page checks your draw file and output folder
and shows which model families and ticket-solver dependencies are installed.
**CUDA unverified** means the page has not tested the graphics card.
**Forecast capability unverified** means a model family has its prerequisites installed.
Run `dynamix-health --deep` to see which models can produce a forecast.
**Forecast capability unavailable** means the app cannot currently offer a forecast.

Click **Download health JSON** to save the same report shown on the page.
To test each model with a small synthetic forecast, run
`dynamix-health --deep` in the same environment.

### Do the steps

1. **Data** — see your draws in a table. Add a new one with the form. The form
   checks your numbers before it saves.
2. **Train** — click **Full training** to learn from every draw (slow). Or click
   **Add new draw to notes** (fast). You watch the progress bar. You can press
   **Stop** at any time.
3. **Forecast** — click **Make tickets**. Your tickets show in a table. You can
   download them.

### Stop and recover a job on Windows

Press **Stop** on the panel where you started the run. Windows ends the command
and its owned workers, including optimizer solver processes. The panel waits up
to five seconds for termination confirmation. **Stopped** means the app
confirmed that the owned computation ended. If the run had already finished,
the panel reports that outcome. If Windows cannot confirm termination, the
run may be unable to start more workers. Use **Retry Stop** on the panel.
Shut down the GUI server if you need to stop its jobs after losing the original
browser session.

Windows can end the process during a calculation or write. Work since the last
completed save may be lost. Training checkpoints, current and historical optimizer
summaries, optimizer state files and forecast JSON replace an existing file only
after a complete new file has been written. On Windows, the app retries a denied
replacement for about one second. If it still cannot replace the file, the
previous save stays in place. A stop can leave temporary files,
partial diagnostics or an interrupted export. Optimizer state and its metadata
are saved independently and can reflect different completed saves.

Resume training from **Resume from** in Advanced settings or with
`dynamix-stat --resume latest`. If needed, choose an earlier valid numbered
checkpoint from the configured Stats directory. Resume a single-split optimizer
run with `dynamix-opt --resume latest` and the same grid and settings. Walk-forward
evaluation restarts its folds in a new run. Previously published reports remain
available as saved results.

### It is the same as the commands

Each button runs the same step as a command in this guide. Nothing new to learn.
Numbers show up in the same `Output` folder either way.
