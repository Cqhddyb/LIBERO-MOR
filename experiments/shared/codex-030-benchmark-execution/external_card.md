# VLA-Diag | Local diagnostic card

`SmolVLA-LIBERO-external` at `9a9f6413e42c0f332fccbce9a0dc796af2790f82cf002f791cdbf7e01e1afca8`

Split: **core**. Recorded CPU checks: 560. Not a leaderboard submission. Pace untested. Training history and architectural cause not identified.

Card: `6f5b6ad8e623fc07520679decdc894f612058cb78e0c2bd4c5416bb2de58df55`

Manifest: `dfc176704701903435cc9c47ed66ec99d04c0229c9110f900c468bea7d382c84`

Clean tasks with at least **1, 2, 3, 4, 5** successes in five different starts: 16/20, 15/20, 12/20, 7/20, 3/20, respectively. These are not retries.

Strict requires the goal and no monitored finger contact over the final ten steps. Other contact counts an episode once for at least three consecutive steps with finger contact outside the requested targets and allowed receivers. NC and untested cases are not scored as failures.

## Where did strict outcomes change?

Each intervention is paired with its own clean start. Gains and losses are counts, not percentages. Do not sum probes: clean starts recur.

| Probe | Strict | Gained vs clean | Lost vs clean | Other contact (3+ consecutive) | Strict then lost | Strict20 / followed | Later lost / strict20 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `s0` | 53/100 | - | - | 13/100 | 5 | 57/58 | 5/57 |
| `C1C2_swapped_B` | 4/25 | 2 | 16 | 6/25 | 0 | 4/4 | 0/4 |
| `C1_spatial` | 4/55 | 4 | 31 | 28/55 | 0 | 4/4 | 0/4 |
| `C2_rebind` | 15/80 | 4 | 35 | 45/80 | 1 | 16/16 | 1/16 |
| `C3a_displacement` | 0/40 | 0 | 24 | 8/40 | 0 | no opportunities | no opportunities |
| `C3b_grasp_slip` | 14/40 | 2 | 12 | 3/40 | 1 | 14/14 | 1/14 |
| `C4a_exo_bg_ctrl` | 18/40 | 3 | 6 | 7/40 | 1 | 18/19 | 1/18 |
| `C4a_exo_target_occl` | 14/40 | 3 | 10 | 8/40 | 7 | 19/20 | 7/19 |
| `C4b_wrist_blackout` | 0/40 | 0 | 21 | 1/40 | 0 | no opportunities | no opportunities |
| `C4c_proprio_offset` | 21/40 | 7 | 7 | 6/40 | 2 | 23/23 | 2/23 |
| `C5a_transient_occl` | 14/35 | 3 | 4 | 0/35 | 1 | 14/14 | 1/14 |
| `C5b_subgoal_interrupt` | 14/25 | 3 | 2 | 0/25 | 0 | 14/14 | 0/14 |

Strict then lost counts episodes with an earlier strict window but a non-strict endpoint. Strict20 requires 20 more strict steps immediately after that first window. Followed counts only those with room for all 20. A follow-up can pass before the final loss.

Rebound requests ending at the old goal (strict): 9/80. This does not establish intent.

## Which object was grasped first after the swap?

All 25 complete quartets, not just those that passed both original requests. 50 swapped requests:

| First stable grasp | Strict | Not strict |
| --- | --- | --- |
| target | 4 | 5 |
| partner | 0 | 25 |
| other | 0 | 0 |
| none | 0 | 16 |

Four-cell signatures: `AABB`: 4, `ABBA`: 2, `mixed_or_partial`: 19. Both originals strict: 1/25 quartets.
Order: original A, original B, swapped A, swapped B. ABAB follows the requested identity, ABBA follows the original request-specific slots, and AABB follows one slot. These are observed choices, not evidence of a particular internal mechanism.

## What happened on clean starts?

Rows partition the first stable grasp; columns partition the observed outcome. Reaching the goal need not involve a stable grasp.

| First grasp | No touch | Touch only | Grasp, no goal | Goal, no strict window | Strict then lost | Strict |
| --- | --- | --- | --- | --- | --- | --- |
| none | 4 | 11 | 0 | 0 | 0 | 0 |
| other_or_multiple | 0 | 2 | 0 | 0 | 0 | 4 |
| requested_set | 0 | 0 | 18 | 7 | 5 | 49 |

Motion: not observed. A first grasp and a later goal do not establish carry or release.

## What happened after a drop?

Trigger: 34/40. Confirmed / triggered: 34/34. Regrasp / confirmed: 22/34. Relift / regrasp: 22/22. Strict / confirmed: 14/34. Strict over all requests: 14/40.

## What happened after an interruption?

No first subgoal: 1. Too late to observe: 0. Undo or loop-back / observed: 15/24. Strict / observed: 14/24. Returning need not be an error.

This report recomputes statistics from recorded evidence. It does not rerun physics, verify checkpoint ownership, or infer why a policy failed.
