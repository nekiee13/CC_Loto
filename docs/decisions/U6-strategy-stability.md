# U6 historical strategy evaluation

## Owner decisions

On 10 December 2026 the owner accepted the recommendations in the independent
matrix review. The owner-session decision is recorded in
`CC_20261210T042035Z_owner-u6-decisions`. U6 implementation and conditional
publication were authorized directly. Formal acceptance remains with the owner.

Require complete matched economic exposure and measured calibration across
every planned fold. Award the recommendation to every exactly tied, eligible
leader. Compare unrounded scores. Use an advisory seed sensitivity threshold
strictly above €0.05 per evaluated draw in population standard deviation.
Report seed-dependent changes in gate outcomes and overall eligibility.
At 80 draws the threshold is €4 of total-net SD. The threshold measures RNG
dependence under the historical replay and does not identify skill or luck.

The dimensionless stability score uses equal fold weights, a fixed €1/draw
scale, a dispersion weight of 0.5 and a calibration weight of 1. Its
conservative bounds are −2.5 and 1. With equal +€2 edges over 18 draws,
the bounded terms are each 2/(18+2) = 0.10 and their SD is zero.
ECE 0.10 reaches the floor and fails. ECE 0.09 gives 0.01 and passes the
score gate. The limit on fold ECE independently protects against poor
calibration even when returns would yield a positive score. The ECE penalty
also differentiates candidates inside that limit. Brier remains a diagnostic
because it reflects both calibration and predictive resolution. Mean fold
ECE describes typical fold calibration and can differ from recomputing ECE
on all draws pooled together. The draw-specific event is success at its chosen
H. The mean includes measured zero and withholds an estimate for missing data.
Fold length affects the conversion to EUR/draw. Stake and portfolio size
affect returns, so this score compares candidates at matched exposure within
one run.

## Evidence at the published parent

At commit `a8afdeaf663b4b8c7cbb98d23b6f710d713db7ef`, the CLI builds an
OptConfig and dispatches optimize to the same entry point used by direct-config
callers. The orchestrator resolves and loads one StatGrid, expands its rows,
orders unique draw IDs and plans the folds. Each fold creates its own output
directory, initializes state, builds TRAIN truth tables and fits a logistic
regression (L-BFGS) with three-fold isotonic calibration. The fit does not
consume the configured strategy seed. Engines select tickets from masked
EVAL features, then reveal truth to score the frozen portfolio. Bandit updates
the chosen arm after scoring. Evolutionary searches TRAIN and applies its
winning genome to EVAL.

The original random control uses the configured seed. The control distribution
uses consecutive seeds starting at zero. The U1 draw bootstrap holds the
original control net fixed. The diagnostics writer emits current and history
files for observations, grouped calibration and the final scoreboard. The U2
publisher reads each fold's current summary, keeps valid matched economics
for aggregation and publishes the CSV before the completed JSON. The
maintained Optimize & Score page reads the newest top-level walk-forward JSON
and its sibling CSV. It independently discovers the normal scoreboard by its
current filename or newest top-level history file. Normal state discovery
looks under the direct children of the normal State directory.

The default strategy set is greedy, MILP and bandit. Evolutionary is opt-in
and uses the report key `evolutionary`. Both stochastic strategy functions
already accept the configuration, fitted engine, grid, draw IDs and mutable
state as arguments. Their returns contain the individual draw diagnostics.
U6 can vary their RNGs at that call boundary. The primary orchestrator owns
checkpoint writes. Reusing the functions requires no edits to strategy
internals. U6 lists U1 and U2 as dependencies. The sequence describes an
optional analytic-null gate and U18.4 describes an extract-on-touch split.
Neither supplies a missing input to the three U6 gates.

## Reproducible parent witnesses

* The integration builder `two_candidates()` supplies seven synthetic draws.
  CLI windows 3/2, default optimizer set, one ticket, beam 4, two control
  distribution seeds and primary seed 123 produced six CSV and JSON rows.
  In each row, net was €999,996, control net €3,996, edge €996,000 and the
  edge interval [−€4,000, €1,996,000]. The verdict was NO_EDGE. Each strategy
  had two evaluated draws, matched exposure, available ECE and Brier of
  0.49999999900000003, and an empty exclusion reason (JSON null, CSV blank).
  Bandit, greedy and MILP appeared under those names in both formats.
* `three_hit_grid()` supplies 120 draws, with 40 TRAIN and 40 EVAL per fold.
  Greedy plays one ticket at €2 per draw, wins the default €10 three-hit prize
  on 39 draws and misses once. Both folds yield €310 net, −€40 control,
  +€350 edge, a [+€320, +€360] interval and ECE 0.02499999900000016.
  U1 labels both ROBUST_EDGE. The width is exactly €1 per evaluated draw.
* Extending the fixture to three EVAL folds and concentrating the TRAIN
  value pool for the third control produces edges of +€350, +€350 and
  −€39,999,610. All three measured ECE values are the same as above.
  The first two intervals remain positive. This exercises the effect of
  dispersion on an otherwise calibrated majority.
* On `two_candidates()`, two real bandit arms with overlap caps 1/6 and hit
  targets 3/4 yield total nets of €2,149,984 and €2,049,984 at seeds 123 and
  124. Both play two tickets on each of four EVAL draws with the same fit.

All figures describe constructed historical evaluations.

## Seed replay and checkpoint compatibility

The observation for each seed is the sum of its strategy net EUR over the
same planned EVAL draws. Dividing by the common draw count before comparing
seeds gives the same population SD per draw as dividing their total-net
population SD by that count. The report retains total-net variance (EUR²),
variance of net per draw ((EUR/draw)²), per-draw SD, the seed sequence and
the observations. The primary checkpoint identity stays unchanged. Resume
verifies both the recorded seed and the primary draw diagnostics against a
fresh replay before treating cached economics as the primary observation.
Replica strategy state is private memory. A failed replica can leave its
own observation unavailable while primary output, checkpoint and discovery
continue normally.

On the seven-draw two-candidate fixture with three TRAIN draws, two tickets,
overlap cap 7, beam 25, evolutionary population 2 and one generation, seeds
125 and 126 chose different TRAIN winners and returned €2,099,984 and
€3,999,984 on the four EVAL draws. The fitted engine and both windows were
identical. On a separate calibration fixture, two seeds with the same EVAL
profits and success labels had different portfolio probabilities. U1
recomputed ECE from the observations and U6 reported a calibration and
eligibility flip even though net variance was zero.
