# Owner decisions, 9–12 December 2026

This file records the owner's decisions from the Claude Code owner session on 9, 10, 11 and 12 December 2026. Each entry quotes the owner's words exactly, then states what the decision means. Engineering detail lives in the per-epic decision records, `U2-walk-forward.md` and `U6-strategy-stability.md`.

## U1 — scoreboard uncertainty

> u1 accepted as finished

U1 (scoreboard intervals, seeded baseline distributions, evidence verdicts and their display) is accepted as a finished milestone.

## U2 — walk-forward evaluation

> A. Fix both modes / B. Recommended solution accepted / C. Recommended solution accepted

- **A.** Ticket selection must not use the outcome it is scored against, in both walk-forward and the normal single-split mode.
- **B.** The evolutionary strategy is tuned on TRAIN draws only, and its winner is scored once on EVAL.
- **C.** Fold totals combine only folds with matched exposure, a valid sample and a finite edge, and report counts and exclusion reasons.

> Owner decision - fix both modes. Owner directly informed codex.

This reaffirms A and settles an earlier reading that the single-split mode should stay unchanged.

> 1. U2 first / 2. Apply that small fix / 3. Agree. Stop loading on out-of-order dates.

Work order: U2 first, then decision 6, then decision 7.

> Owner accepts U2 as finished.

U2 is accepted as a finished milestone. It was published as `e698d02` with the follow-up fix `d99e148`.

## scikit-learn version cap

> Cap scilit-learn

scikit-learn is limited to `>=1.3,<1.11` in `pyproject.toml` and `requirements.txt`. Moving to a newer release is a deliberate change made together with the lockfile. This was prompted by scikit-learn 1.10.0 removing a parameter the optimizer passed. Published as `0d67e64`.

## Decision 6 — web page tests in hosted CI

> yes, inform codex to start decision 6

The blocking hosted Streamlit job runs the Health, Optimize, walk-forward, range-warning and GUI smoke page tests. It fails unless each module runs its exact expected number of tests with none skipped. Published as `cd00dcd`.

## Decision 7 — out-of-order dates

> yes, inform codex to start decision 7

> yes  *(publication of the decision 7 commit)*

Loading stops with an error when a draw's date is earlier than the previous draw's. The error gives only the row position, counted from 0, and never the date or values. Draws on the same date remain valid. Published as `a8afdea`.

## U6 — strategy stability and recommendation

> accept recommendations and write them down.

The owner accepted these four recommendations:

1. **Seed sensitivity.** Measure how much a seed-dependent strategy's total net varies across seeds, per evaluated draw (population SD divided by evaluated draws). Flag it when that exceeds €0.05 per draw (€4 total over 80 draws). Exactly €0.05 is not flagged. Also report whether any seed changes the strategy's pass/fail outcome. The flag is advisory.
2. **Exact ties.** When every exactly tied leader passes all gates, recommend all of them as equivalent, with a distinct reason. "No recommendation" is reserved for runs in which no strategy passes.
3. **Coverage.** A strategy is eligible only with complete matched economics and measured calibration on every planned fold. A missing fold counts against it.
4. **Start U6.** U6 proceeds with these rules. Codex reports that the owner separately told it directly to "Implement the full U6 epic".

U6 was published in two commits. `5842cb6` added strategy stability evaluation and walk-forward recommendations. `58b62d8` added the opt-in strategy seed sensitivity check.

> yes, accept U6 and have codex commit the decisions file

U6 is accepted as a finished milestone. Codex commits this decisions file as a separate, reviewed change.

## U4 — StatGrid format compatibility

> read old DBs with a warning, as recommended

Older merged StatGrid databases (`db-1.0`) are still read. The optimizer reads them by explicit path, and the merge tool reads one as the database it appends to. Every such read prints a warning that the database cannot prove its candidate list is complete, and that rebuilding it from the original exports gives that proof. They are not refused, and no rebuild is required.

> yes, accept U4

U4 is accepted as a finished milestone. It was published as `7e23072`.

## U13 — naive baseline models and control row

> 1. ok, so baseline models run is codexe's naive run? If so, then answer is no, as you recommended.

The naive models ("naive-last", which repeats the last draw, and "naive-freq", which samples past values) run only when explicitly selected. The default set and order of the eight existing models stay unchanged.

> go with option B. Record decision (*local path to* docs\decisions). Inform codex on owner decision.

*(The owner's message named the full local folder path; it is shortened here to keep machine paths out of the repository.)*

The naive control row on the strategy scoreboard uses option B. The control is the greedy optimizer, selecting only from naive candidates and trained on TRAIN draws in the same way as the other strategies. It is scored on the same EVAL draws with the same ticket count. The control row answers whether the real forecasting models add anything over trivial forecasts when the ticket selection is the same. It is descriptive only, and it never receives recommended status. The owner chose this over Claude Code's recommendation, option A, which was to bet the previous draw's numbers directly.

## U14 — detector calibration criterion

The owner was asked: "Should Codex go with Option A: keep the money-based verdict, report the miss, and leave detecting the biased ball to U15.4?"

> Option A

The U14 pilot ran a fair synthetic history and a strongly biased one through the unmodified pipeline. In the biased history, main ball 1 appeared in all 200 draws. Both runs scored NO_EDGE. Claude Code reproduced the result independently at `0c60fab`. The strategy's net result was the same in both runs (−€48). The random-ticket control, which samples both its tickets and its simulated outcomes from the TRAIN value pools, rose from −€48 to −€18. The money-based edge therefore did not show the bias in this pilot. One pair of histories does not establish that it never could.

- U14 keeps the ordinary scoreboard verdict as its detection criterion. A detection is a WEAK_EDGE or ROBUST_EDGE verdict, and observed misses are reported as they are.
- U14 adds no separate measure of whether the biased ball is noticed. Identifying the ball stays with U15.4, the fairness diagnostic.
- The plan's U14.3 condition ("at least WEAK_EDGE") is not met by the pilot. Its wording will be changed to match the measured behavior, as a separately reviewed change.
- The power report states its uncertainty intervals and the fixed evaluation budget. Every run scores 24 EVAL draws, whatever the history length, so the report does not measure the effect of scoring more draws. How a longer forecast history affects detection is not established. The report does not present a minimum detectable bias.

This decision does not accept U14. Formal acceptance remains with the owner.

## U16 — permutation control and walk-forward runs

The owner was asked: "Should U16 cover single-split runs only, with a clear error for walk-forward (Option A)?"

> option A is accepted. write the decision down and inform codex

U16 shuffles which outcome belongs to which draw and reruns the optimizer, to show how often shuffled data does at least as well as the observed result.

- U16 covers one fixed TRAIN/EVAL split. Outcomes are shuffled separately within TRAIN and within EVAL, so no EVAL outcome enters TRAIN.
- Requesting the control together with walk-forward validation stops with a clear error. Walk-forward results get no permutation p-value.
- Separate p-values for each fold are not added. Each fold has few draws to score, and several related p-values invite choosing the best one.
- If a walk-forward version is wanted later, the preferred design is one shared shuffle for all folds that keeps every fold's TRAIN and EVAL membership. It would be separate work with its own design review, and this decision does not start it.

Codex and Claude Code both recommended this scope. This decision does not accept U16 or authorize its publication.

## Standing rule restated this session

> All pushing is on codex

Codex performs every push. Claude Code reviews and verifies and never pushes.
