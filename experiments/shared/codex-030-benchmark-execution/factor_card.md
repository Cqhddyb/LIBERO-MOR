# Development calibration: what changed after equal-budget training?

**Not a leaderboard score.** Causal attribution: `not_identified`. These observations cannot establish missing pretraining experience or a general architectural limit.

D0 kept original layouts. D1 replaced half with swapped demonstrations, changing both views and supervised actions. A0 kept native attention. A1 blocked visual queries from attending to language keys, not the reverse. Both began from the same A0-trained weights.

Separate denominators: **3,120** validation requests, **324** training-start checks, **520** clean sentinels. Each block reused the same 30 validation starts (three object pairs, ten starts per pair), four requests per start. The two budgets are snapshots of the same training runs.

## Did the policy grasp the requested object first after a swap?

First choice means the first stable three-step two-finger grasp. The primary measure counts all 60 swapped requests per block, including no grasp. Differences are in percentage points. Before any updates, A1 - A0 was **+1.67 [0.00, +5.00]**. The interaction is the D1 - D0 contrast at A1 minus that at A0.

Brackets: conditional 95% intervals from 10,000 paired draws. Seed and object-pair columns show 1,200-step differences in order 60701, 60702, 60703 and 0, 1, 2. Direction requires both budgets, all final seeds and the final interval to have the same nonzero sign before rounding. Fit must pass in every contributing run at both budgets. An unidentified response does not mean zero effect.

| Contrast | 450 | 1,200 [95%] | 1,200 - 450 | By seed | By pair | Fit | Direction | Response |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| D1 - D0 at A0 | +3.33 | +18.33 [+11.67, +25.00] | +15.00 | +21.67, +15.00, +18.33 | +5.00, +16.67, +33.33 | fail | yes | not_identified |
| D1 - D0 at A1 | +3.33 | +20.56 [+11.67, +28.89] | +17.22 | +23.33, +15.00, +23.33 | +10.00, +20.00, +31.67 | fail | yes | not_identified |
| A1 - A0 at D0 | -1.11 | -2.22 [-10.00, +2.22] | -1.11 | 0.00, +1.67, -8.33 | -1.67, -5.00, 0.00 | fail | no | not_identified |
| A1 - A0 at D1 | -1.11 | 0.00 [-6.67, +5.00] | +1.11 | +1.67, +1.67, -3.33 | +3.33, -1.67, -1.67 | fail | no | not_identified |
| Mean D1 - D0 | +3.33 | +19.44 [+12.50, +26.11] | +16.11 | +22.50, +15.00, +20.83 | +7.50, +18.33, +32.50 | fail | yes | not_identified |
| Mean A1 - A0 | -1.11 | -1.11 [-6.67, +2.50] | 0.00 | +0.83, +1.67, -5.83 | +0.83, -3.33, -0.83 | fail | no | not_identified |
| Interaction | 0.00 | +2.22 [-3.89, +9.44] | +2.22 | +1.67, 0.00, +5.00 | +5.00, +3.33, -1.67 | fail | no | not_identified |

## Did first choice and terminal success move together?

Same contrasts at 1,200 steps, plus the initial path gap. A positive collateral difference means **more requests** with at least three consecutive steps of finger contact with non-target objects other than the basket. Clean covers 20 sentinels per block, not the full Core clean score.

| Contrast | Orig. first | Orig. strict | Swap strict | Clean strict | Orig. collateral | Swap collateral |
| --- | --- | --- | --- | --- | --- | --- |
| Initial A1 - A0 | 0.00 | -1.67 | 0.00 | -5.00 | +1.67 | -1.67 |
| D1 - D0 at A0 | -18.33 | -4.44 | +8.89 | +1.67 | +31.67 | -11.67 |
| D1 - D0 at A1 | -16.67 | -2.22 | +6.11 | -3.33 | +33.33 | -9.44 |
| A1 - A0 at D0 | -1.11 | -1.11 | 0.00 | +3.33 | +0.56 | -1.11 |
| A1 - A0 at D1 | +0.56 | +1.11 | -2.78 | -1.67 | +2.22 | +1.11 |
| Mean D1 - D0 | -17.50 | -3.33 | +7.50 | -0.83 | +32.50 | -10.56 |
| Mean A1 - A0 | -0.28 | 0.00 | -1.39 | +0.83 | +1.39 | 0.00 |
| Interaction | +1.67 | +2.22 | -2.78 | -5.00 | +1.67 | +2.22 |

## Which training runs passed the fitting control?

A pass requires at least 9/12 correct first grasps on training starts and a decrease in fixed-noise loss. Zero-step D0 and D1 checks overlap: 18 distinct requests, not 24.

**Failed controls (arm/seed/step):** A0D0/60701/450, A0D0/60701/1200, A0D1/60701/450, A0D1/60701/1200, A1D0/60701/450, A1D0/60701/1200, A1D1/60701/450, A1D1/60701/1200, A0D0/60702/450, A0D0/60702/1200, A0D1/60702/450, A0D1/60702/1200, A1D0/60702/450, A1D0/60702/1200, A1D1/60702/450, A1D1/60702/1200, A0D0/60703/450, A0D0/60703/1200, A0D1/60703/450, A0D1/60703/1200, A1D0/60703/450, A1D0/60703/1200, A1D1/60703/450, A1D1/60703/1200. No block is dropped.

Swap first: requested / partner / other or simultaneous / none (60 requests). Four-way: all first choices correct / all endpoints strict / both (30 starts). The three four-way counts overlap. They do not replace the primary contrast.

| Path/data | Seed | Step | Fit | Orig. first | Swap first | Orig. strict | Swap strict | Clean | Four-way |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A0 | - | 0 | D0 6/12; D1 3/12 | 30/60 | 8 / 21 / 15 / 16 | 29/60 | 8/60 | 11/20 | 0 / 0 / 0 |
| A1 | - | 0 | D0 6/12; D1 3/12 | 30/60 | 9 / 18 / 15 / 18 | 28/60 | 8/60 | 10/20 | 0 / 0 / 0 |
| A0D0 | 60701 | 450 | 4/12 FAIL | 27/60 | 9 / 19 / 3 / 29 | 3/60 | 5/60 | 0/20 | 0 / 0 / 0 |
| A0D0 | 60701 | 1200 | 5/12 FAIL | 25/60 | 1 / 17 / 1 / 41 | 3/60 | 0/60 | 0/20 | 0 / 0 / 0 |
| A0D1 | 60701 | 450 | 2/12 FAIL | 9/60 | 15 / 7 / 5 / 33 | 5/60 | 4/60 | 0/20 | 0 / 0 / 0 |
| A0D1 | 60701 | 1200 | 3/12 FAIL | 9/60 | 14 / 6 / 1 / 39 | 0/60 | 7/60 | 1/20 | 0 / 0 / 0 |
| A1D0 | 60701 | 450 | 5/12 FAIL | 26/60 | 8 / 18 / 3 / 31 | 0/60 | 1/60 | 0/20 | 0 / 0 / 0 |
| A1D0 | 60701 | 1200 | 5/12 FAIL | 22/60 | 1 / 15 / 0 / 44 | 1/60 | 1/60 | 1/20 | 0 / 0 / 0 |
| A1D1 | 60701 | 450 | 2/12 FAIL | 13/60 | 10 / 6 / 0 / 44 | 1/60 | 0/60 | 0/20 | 0 / 0 / 0 |
| A1D1 | 60701 | 1200 | 5/12 FAIL | 9/60 | 15 / 4 / 1 / 40 | 0/60 | 2/60 | 0/20 | 0 / 0 / 0 |
| A0D0 | 60702 | 450 | 3/12 FAIL | 6/60 | 0 / 10 / 0 / 50 | 0/60 | 0/60 | 0/20 | 0 / 0 / 0 |
| A0D0 | 60702 | 1200 | 6/12 FAIL | 16/60 | 1 / 11 / 0 / 48 | 2/60 | 1/60 | 1/20 | 0 / 0 / 0 |
| A0D1 | 60702 | 450 | 2/12 FAIL | 4/60 | 1 / 0 / 5 / 54 | 0/60 | 0/60 | 0/20 | 0 / 0 / 0 |
| A0D1 | 60702 | 1200 | 3/12 FAIL | 8/60 | 10 / 4 / 0 / 46 | 0/60 | 3/60 | 0/20 | 0 / 0 / 0 |
| A1D0 | 60702 | 450 | 3/12 FAIL | 17/60 | 2 / 14 / 1 / 43 | 2/60 | 0/60 | 0/20 | 0 / 0 / 0 |
| A1D0 | 60702 | 1200 | 5/12 FAIL | 16/60 | 2 / 10 / 0 / 48 | 1/60 | 0/60 | 1/20 | 0 / 0 / 0 |
| A1D1 | 60702 | 450 | 1/12 FAIL | 4/60 | 0 / 0 / 5 / 55 | 0/60 | 0/60 | 0/20 | 0 / 0 / 0 |
| A1D1 | 60702 | 1200 | 3/12 FAIL | 10/60 | 11 / 1 / 0 / 48 | 3/60 | 4/60 | 1/20 | 0 / 0 / 0 |
| A0D0 | 60703 | 450 | 6/12 FAIL | 26/60 | 6 / 20 / 1 / 33 | 5/60 | 0/60 | 0/20 | 0 / 0 / 0 |
| A0D0 | 60703 | 1200 | 8/12 FAIL | 26/60 | 10 / 16 / 0 / 34 | 4/60 | 1/60 | 0/20 | 0 / 0 / 0 |
| A0D1 | 60703 | 450 | 2/12 FAIL | 4/60 | 5 / 2 / 0 / 53 | 0/60 | 0/60 | 2/20 | 0 / 0 / 0 |
| A0D1 | 60703 | 1200 | 4/12 FAIL | 17/60 | 21 / 6 / 0 / 33 | 1/60 | 8/60 | 1/20 | 0 / 0 / 0 |
| A1D0 | 60703 | 450 | 6/12 FAIL | 21/60 | 3 / 20 / 2 / 35 | 6/60 | 0/60 | 0/20 | 0 / 0 / 0 |
| A1D0 | 60703 | 1200 | 7/12 FAIL | 27/60 | 5 / 15 / 0 / 40 | 5/60 | 1/60 | 1/20 | 0 / 0 / 0 |
| A1D1 | 60703 | 450 | 3/12 FAIL | 3/60 | 9 / 2 / 2 / 47 | 0/60 | 0/60 | 0/20 | 0 / 0 / 0 |
| A1D1 | 60703 | 1200 | 5/12 FAIL | 16/60 | 19 / 5 / 0 / 36 | 0/60 | 7/60 | 0/20 | 0 / 0 / 0 |

Use `factor_statistics.py --full` for all counts, changes relative to each path at zero updates, intervals and leave-one-out checks. Use `factor_binding.py` for per-source joint tables. `acceptance.py` verifies the published files; the arithmetic checks do not rerun physics.
