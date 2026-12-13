# Detector power for a planted main ball

The measurements below are historical and use the simulated-draw comparator. Current product runs score the TRAIN-sampled control tickets on each matching EVAL draw and pair strategy and control profits by draw ID for the edge interval.

## Exploratory results on Windows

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

The [measured observations](../src/dynamix/calibration_evidence/power.json) give the history hash, inclusion count, grid ID and fingerprint, ordinary verdict and reason, interval, and elapsed stage times for each replicate. Run the opt-in sweep in a fresh directory to regenerate this file, together with the per-history logs, exports and diagnostics. Allow five minutes on the measured host under similar load; this sweep took 4 min 37 s. The sweep always starts fresh.

```powershell
python -m dynamix.detector_calibration --sweep --directory synthetic-power-run
```
