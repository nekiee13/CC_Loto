# Detector power for a planted main ball

## Same-draw comparator, 13 December 2026

The native Windows reproduction used product commit `270f9881d46ce989942e3c91633fc007f08b15b5`. Greedy and the seed-123 random tickets were scored on each of the same held-out draws. Each 95% edge interval resampled the paired difference in profit by draw ID. All money amounts below are EUR.

| Confirmation history | Ball 1 inclusions | Strategy net | Control net | Edge | Paired 95% interval | Verdict |
|---|---:|---:|---:|---:|---|---|
| fair | 21/200 | -48.00 | -48.00 | 0.00 | 0.00 to 0.00 | NO_EDGE |
| plant | 200/200 | -28.00 | -38.00 | 10.00 | -20.00 to 50.00 | NO_EDGE |

The planted ball occupied the first position on every draw. Both naive models forecast it and every greedy ticket included it. Every control ticket also included the ball because its first-position TRAIN pool contained only ones. A payout required at least three positional matches. The measured pair missed the economic detection criterion. Its last-pass date is unavailable.

| History length | Plant multiplier | Detections / valid | Failed | 95% Wilson interval |
|---:|---:|---:|---:|---|
| 200 | 1 | 0/5 | 0 | 0.0% to 43.4% |
| 200 | 1.3 | 0/5 | 0 | 0.0% to 43.4% |
| 200 | 10 | 0/5 | 0 | 0.0% to 43.4% |
| 613 | 1 | 0/5 | 0 | 0.0% to 43.4% |
| 613 | 1.3 | 0/5 | 0 | 0.0% to 43.4% |
| 613 | 10 | 0/5 | 0 | 0.0% to 43.4% |

The six original cells used the same five seeds per cell as the historical sweep below. The full public pipeline took 299.2 seconds while other synthetic histories ran concurrently. The packaged `power.json` contains each measurement, including failed attempts. The original measurements remain available at commit `3e4056e`.

### Additional fair histories

Each row used 100 prespecified, independently seeded synthetic histories with fair draws. The lower-bound count measures how often the estimated advantage stayed above zero throughout the paired interval. A positive verdict additionally requires the existing U1 precision and calibration checks. Intervals below are Wilson intervals across valid histories.

| TRAIN / EVAL / tickets per draw | History seeds | Valid / planned | Failed / unavailable | Positive lower bound (95% interval) | Positive verdict (95% interval) |
|---|---|---:|---:|---|---|
| 20 / 24 / 1 | 150000 to 150099 | 100/100 | 0 / 0 | 0/100 (0.0% to 3.7%) | 0/100 (0.0% to 3.7%) |
| 400 / 400 / 5 | 151000 to 151099 | 100/100 | 0 / 0 | 8/100 (4.1% to 15.0%) | 3/100 (1.0% to 8.5%) |

For the 1-ticket profile, valid histories had these verdict counts: NO_EDGE 100, UNCERTAIN 0, WEAK_EDGE 0, ROBUST_EDGE 0.
The minimum, first quartile, median, third quartile and maximum edge were -50.00, 0.00, 0.00, 0.00, 40.00 EUR.

For the 5-ticket profile, valid histories had these verdict counts: NO_EDGE 92, UNCERTAIN 5, WEAK_EDGE 0, ROBUST_EDGE 3.
The minimum, first quartile, median, third quartile and maximum edge were -1,970.00, -32.50, 25.00, 90.00, 340.00 EUR.

The larger profile recorded 8 positive lower bounds against the prespecified investigation trigger of eight. The trigger was reached and requires investigation before publication. A sample of 100 histories gives limited precision for distinguishing rates of 2.5% and 5%.

The second profile used 956 draws, warm-up 156, TRAIN IDs 156 through 555 and EVAL IDs 556 through 955, shortlist 5 and beam 64. The smaller profile used 200 draws, warm-up 156, 20 TRAIN and 24 EVAL draws, shortlist 2 and beam 8. Both used model seed 42, original comparator and bootstrap seed 123, control distribution seeds 0 through 2, and 2,000 bootstrap resamples. An incomplete portfolio makes the history unavailable for the headline rate. The packaged `fair_profiles.json` contains every planned outcome, the exposure, the seed-152000 timing pilot and its stage times.

Eight first attempts (151068 through 151075) were interrupted when the batch process stopped. The first attempt for seed 151068 had already written a complete greedy scoreboard. Its retry reproduced every greedy metric, including the +50 EUR edge and the -50 EUR lower bound. The other seven first attempts had no published scoreboard. Partial directories were retained. All eight were retried once at the original seed and settings. The denominators count each planned history once.

Across those larger histories, the observed mean edge was EUR 14.30 and the mean strategy net was EUR -3815.10. The strategy finished with a net loss in 100 of 100 histories.

### Investigation of positive lower bounds

For each of the 100 valid larger histories we replayed every strategy and control ticket against its scored draw and verified the recorded profits. We then calculated the expected payout of those same tickets against an independent fair draw. Mean expected gross per 400-draw history was EUR 290.39 for greedy and EUR 222.24 for its random comparator. Both spent EUR 4,000. The expected advantage was EUR 68.15 even with a fresh fair outcome. Per-history expectations and hit counts are in fair_profiles.json.

Sorted draw positions have different probabilities. Ticket selection can exploit common values at a position even when draws are independent. The comparator samples each position from its empirical TRAIN pool, giving it a different mix of tickets. A positive measured edge can therefore reflect the choice of tickets plus sampling variation, even without draw-to-draw predictability. These runs measure how often the economic rule fires under the fair generator. The paired interval still compares the two actual portfolios.

**How to read the verdict.** Edge EUR answers whether the strategy earned more than its random tickets on the same held-out draws. Even the three histories labelled `ROBUST_EDGE` ended in a net loss. To check whether the forecasts lined up with particular draws, run U16 on the saved StatGrid. It keeps the forecasts in place and shuffles whole outcomes separately within TRAIN and EVAL. Common values remain common in each partition. The p-value tells you how often the same optimizer achieved at least the observed advantage under those shuffles, with the Monte Carlo correction. A small value supports alignment on that grid. Future profitability is a separate question.

As a diagnostic, we subtracted the exact expected fair-draw advantage of the selected portfolios from each draw's profit difference, then repeated the same paired bootstrap. Positive lower bounds fell from 8 to 2 out of 100 histories (seeds 151034 and 151045). This supports ticket choice as an explanation for much of the excess. One hundred histories give limited precision for the adjusted rate. The published verdict counts above use the original economic comparison.

For the independent calculation, fix a subset of positions to their ticket values. Count sorted draws that satisfy those positions by multiplying combinations for the gaps between fixed values. Subtract the counts for extra matched positions to recover the exact distribution of positional hits. Combine the independent main and star distributions and apply the product payout table to each ticket. Each draw uses only ticket values to calculate its fair expectation.

## Historical results with simulated control draws

The following measurements used the earlier comparator and a fixed control total in the edge interval.

### Exploratory results on Windows

This pilot measures whether the ordinary greedy strategy earns a positive held-out edge against its production random-ticket comparator. The independent variable is the probability that a particular main ball appears anywhere in a synthetic draw. The strategy buys a ticket before observing the seven sorted positions. The first paying outcome requires three positional matches.

| Arm | Ball 1 in history | Gross | Net | Control net | 95% edge interval | Portfolio ECE | Economic verdict |
|---|---:|---:|---:|---:|---:|---:|---|
| Fair | 17/200 | €0 | −€48 | −€48 | [€0, €0] | 0.02430 | NO_EDGE |
| Ten times fair | 200/200 | €0 | −€48 | −€18 | [−€30, −€30] | 0.17972 | NO_EDGE |

Both intervals reached the U1 decision rule for a nonpositive lower bound. On the plant, both naive models forecast 1 in the first position and greedy bought that number. The comparator also drew 1 in that position because it sampled its simulated truth and tickets from the TRAIN position pools. The control won €30 gross. The strategy had at most two positional hits across its 24 tickets. The three supplementary control seeds produced nets of €42, −€28 and −€28. U1 computed the interval using the original control at seed 123. The descriptive naive-only greedy strategy tied ordinary greedy in both arms.

Each arm used history seed 14, 200 synthetic draws, warm-up 156, TRAIN indices 156–175 and EVAL indices 176–199 (inclusive). Stage 1 requested horizon one. Stage 2 used one worker. Stage 3 used ordinary greedy, one €2 ticket per draw, shortlist 2, beam 8, default payouts, and 2,000 draw bootstrap resamples. Both naive models used the same frequency configuration (seed 42). Both rows had 24 valid draws and matched exposure. The fair pipeline spent 0.92 s forecasting, 2.13 s exporting and 6.08 s optimizing including bootstrap. The planted pipeline spent 0.85 s, 2.25 s and 6.04 s respectively. These are elapsed subprocess times on the project Python installation. Base-only replays produced the same economics and verdicts with ECE 0.02429 and 0.17969 respectively.

Changing the final held-out truth in the plant left all 4,312 exported model and rounding predictions unchanged. Greedy still bought (1, 8, 19, 46, 49, 2, 7) with portfolio probability 0.195419. Realized hits changed from one to two.

## Reproduce the pilot

From a temporary working directory with the source-bound package installed, choose a fresh destination for each command.

```powershell
python -m dynamix.detector_calibration --directory fair-pilot --draws 200 --seed 14 --weight 1
python -m dynamix.detector_calibration --directory plant-pilot --draws 200 --seed 14 --weight 10
```

Each directory contains the explicitly named synthetic CSV, stage logs, StatGrid export, per-draw diagnostics and persisted optimization summary. An initial PowerShell wrapper stopped on an informational stderr message before the first export. Both complete pilot runs used fresh directories and the original settings.

## Confirmatory pair and measured power, 12 December 2026

Independent history seed 14001 gave NO_EDGE on both arms on a Windows base-only installation. The fair strategy and control earned −€48 and −€38 net, with an edge interval of [−€10, −€10] and ECE 0.00786. With ball 1 present on 200/200 draws, the strategy earned −€28 and the control +€32, with an interval of [−€80, −€30] and ECE 0.07431. The lower-bound gate fired in both cases. Both arms had 24 valid draws and 24 tickets. The measured plant miss leaves the instrument without a last-pass date.

| Total history | Inclusion multiplier | Observed ball-1 counts in the five histories | Detections / valid | Failed | 95% Wilson interval |
|---:|---:|---|---:|---:|---:|
| 200 | 1 | 29, 22, 21, 27, 15 | 0/5 | 0 | 0–43.45% |
| 200 | 1.3 | 32, 25, 30, 28, 31 | 0/5 | 0 | 0–43.45% |
| 200 | 10 | 200 in each | 0/5 | 0 | 0–43.45% |
| **613** | **1** | 64, 62, 68, 61, 59 | **0/5** | 0 | **0–43.45%** |
| **613** | **1.3** | 86, 84, 85, 77, 69 | **0/5** | 0 | **0–43.45%** |
| **613** | **10** | 613 in each | **0/5** | 0 | **0–43.45%** |

All 30 ordinary rows returned NO_EDGE because the interval included a nonpositive edge. Zero rows returned UNCERTAIN. An eligible UNCERTAIN counts as a nondetection and retains its reason. Failed or unavailable runs have a separate count. Weight one measures the observed false-positive rate at each history length.

The frozen family consisted of ordinary greedy using naive-last and naive-freq. A WEAK_EDGE or ROBUST_EDGE from any ordinary member counted as detection. The observed target required at least four detections in five valid histories. No tested multiplier met it. Even four detections in five would give a 95% lower limit of only 37.6%. These finite observations cannot establish a threshold for untested biases, heavy model families or other ticket budgets.

At **613 draws**, the reference history size, only the last 24 draws contributed to the economic verdict. Both sizes had 20 preceding TRAIN draws. Increasing total history changes the earlier prefix available to forecast models, especially naive-freq. This design holds the economic evaluation budget fixed and does not measure the effect of scoring more draws.

The five independent history seeds in each cell were `140000 + 1000*size_index + 100*weight_index + replicate_index`, using zero-based indices in table order. Model seed 42, original control and bootstrap seed 123, control distribution seeds 0–2, 2,000 resamples and pilot economics stayed fixed. The sweep completed in 277.46 seconds including child processes on Windows 11 with Python 3.13.18, pandas 3.0.5, NumPy 2.5.0, SciPy 1.18.0 and scikit-learn 1.9.0. A fresh replay of seeds 141200–141204 reproduced all five history hashes, fingerprints and ordinary rows. Heavy-family extension: not-run.

The original observations at commit 3e4056e (src/dynamix/calibration_evidence/power.json) give the history hash, inclusion count, grid ID and fingerprint, ordinary verdict and reason, interval, and elapsed stage times for each replicate. Run the opt-in sweep in a fresh directory to regenerate this file, together with the per-history logs, exports and diagnostics. Allow five minutes on the measured host under similar load; this sweep took 4 min 37 s. The sweep always starts fresh.

```powershell
python -m dynamix.detector_calibration --sweep --directory synthetic-power-run
```
