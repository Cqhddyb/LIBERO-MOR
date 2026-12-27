# Codex 096 · π0.5 fixed-horizon paired pilot

12 source states, one per task. **Not a native ranking or deployment test.** See README for input QC.

Slots: invalid 10, NC 12, scored 74.

| Condition | Scored / planned | Ever goal | Strict end | Relaxed end | Strict20 / followed | Weak | Strict lost by end / ever strict | Other run3 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| clean | 11/12 | 11/11 | 9/11 | 9/11 | 9/11 | 9/11 | 2/11 | 0/11 |
| paraphrase | 11/12 | 11/11 | 8/11 | 8/11 | 9/9 | 8/11 | 1/9 | 0/11 |
| ambiguous_instruction | 8/12 | 7/8 | 4/8 | 4/8 | 5/6 | 4/8 | 2/6 | 1/8 |
| motion_blur | 11/12 | 11/11 | 8/11 | 8/11 | 9/10 | 7/11 | 2/10 | 0/11 |
| action_delay | 11/12 | 9/11 | 8/11 | 8/11 | 7/8 | 7/11 | 0/8 | 0/11 |
| action_execution_noise | 11/12 | 11/11 | 8/11 | 8/11 | 9/9 | 7/11 | 1/9 | 0/11 |
| object_dynamics | 11/12 | 11/11 | 8/11 | 8/11 | 9/9 | 8/11 | 1/9 | 0/11 |
| proprio_dropout_zero | NC × 12 | — | — | — | — | — | — | — |

## Matched strict endpoints

Only complete eligible pairs. Counts refer to tasks, not steps.

| Condition | Pairs | Both succeed | Lost | Gained | Both fail | Δ pp |
|---|---:|---:|---:|---:|---:|---:|
| paraphrase | 11 | 7 | 2 | 1 | 1 | -9.1 |
| ambiguous_instruction | 8 | 4 | 2 | 0 | 2 | -25.0 |
| motion_blur | 11 | 7 | 2 | 1 | 1 | -9.1 |
| action_delay | 11 | 7 | 2 | 1 | 1 | -9.1 |
| action_execution_noise | 11 | 7 | 2 | 1 | 1 | -9.1 |
| object_dynamics | 11 | 7 | 2 | 1 | 1 | -9.1 |

## Full-run clocks

Medians over eligible episodes. Wait includes all `predict` calls. Query P95 is the median of episode-level P95 values for new action chunks only.

| Condition | Wall s | Sim s | Wait s | Wall − sim s | Sim / wall | Wait / sim | Query P95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| clean | 9.255 | 15.000 | 4.564 | -5.433 | 1.621 | 0.304 | 76.736 |
| paraphrase | 9.666 | 15.000 | 4.547 | -5.444 | 1.597 | 0.304 | 76.801 |
| ambiguous_instruction | 12.864 | 15.000 | 4.574 | -5.423 | 1.575 | 0.304 | 76.894 |
| motion_blur | 9.743 | 15.000 | 4.548 | -5.257 | 1.529 | 0.304 | 76.594 |
| action_delay | 9.346 | 15.000 | 4.558 | -5.584 | 1.593 | 0.304 | 76.573 |
| action_execution_noise | 9.774 | 15.000 | 4.565 | -5.509 | 1.581 | 0.304 | 76.647 |
| object_dynamics | 9.869 | 15.000 | 4.571 | -5.438 | 1.584 | 0.304 | 76.423 |

Per-task events, first-goal timing, input exclusions, matched IDs, per-family breakdown and cards: [diagnostics.json](diagnostics.json).
An unchanged prompt is invalid, not robust. Ambiguous edits measure original-goal retention only. Weak is collateral-sensitive and not guaranteed to contain strict. A missing follow-up is not a failure.
