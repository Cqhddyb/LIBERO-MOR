# Matched sensor contrasts

Card: `6f5b6ad8e623fc07520679decdc894f612058cb78e0c2bd4c5416bb2de58df55`

Control to intervention, one policy. Contrasts reuse starts; do not add their counts. The background mask is sized on its own trajectory, not on the divergent target-masked run.

Rows describe the control; columns describe the intervention. **Never** means no strict window, **lost** means a strict window but not a strict endpoint, **terminal** means strict at the end. This does not imply continuous success.

## C4a: `C4a_exo_bg_ctrl` to `C4a_exo_target_occl`

| Control / intervention | never | lost | terminal |
| --- | --- | --- | --- |
| never | 13 | 2 | 6 |
| lost | 0 | 0 | 1 |
| terminal | 6 | 5 | 7 |

| Event | Control | Intervention | Control only | Intervention only |
| --- | --- | --- | --- | --- |
| Ever strict | 19/40 | 21/40 | 6 | 8 |
| Lost after a strict window | 1/40 | 7/40 | 1 | 7 |
| Terminal strict | 18/40 | 14/40 | 11 | 7 |
| Other contact (3+ consecutive steps) | 7/40 | 8/40 | 3 | 4 |
| Goal held with contact in the terminal window | 1/40 | 8/40 | 1 | 8 |
| Terminal if both ever strict | 12/13 | 8/13 | 5 | 1 |
| Terminal if both passed strict20 | 10/11 | 6/11 | 5 | 1 |

Source tasks with at least one joint strict20 pass: 4/8.

Control: strict20 / followed 18/19; later lost / strict20 1/18.

Intervention: strict20 / followed 19/20; later lost / strict20 7/19.

Motion not observed.

## C4b: `s0` to `C4b_wrist_blackout`

| Control / intervention | never | lost | terminal |
| --- | --- | --- | --- |
| never | 16 | 0 | 0 |
| lost | 3 | 0 | 0 |
| terminal | 21 | 0 | 0 |

| Event | Control | Intervention | Control only | Intervention only |
| --- | --- | --- | --- | --- |
| Ever strict | 24/40 | 0/40 | 24 | 0 |
| Lost after a strict window | 3/40 | 0/40 | 3 | 0 |
| Terminal strict | 21/40 | 0/40 | 21 | 0 |
| Other contact (3+ consecutive steps) | 8/40 | 1/40 | 7 | 0 |
| Goal held with contact in the terminal window | 4/40 | 0/40 | 4 | 0 |
| Terminal if both ever strict | no opportunities | no opportunities | 0 | 0 |
| Terminal if both passed strict20 | no opportunities | no opportunities | 0 | 0 |

Source tasks with at least one joint strict20 pass: 0/8.

Control: strict20 / followed 23/24; later lost / strict20 3/23.

Intervention: strict20 / followed no opportunities; later lost / strict20 no opportunities.

Motion not observed.

## C4c: `s0` to `C4c_proprio_offset`

| Control / intervention | never | lost | terminal |
| --- | --- | --- | --- |
| never | 11 | 1 | 4 |
| lost | 0 | 0 | 3 |
| terminal | 6 | 1 | 14 |

| Event | Control | Intervention | Control only | Intervention only |
| --- | --- | --- | --- | --- |
| Ever strict | 24/40 | 23/40 | 6 | 5 |
| Lost after a strict window | 3/40 | 2/40 | 3 | 2 |
| Terminal strict | 21/40 | 21/40 | 7 | 7 |
| Other contact (3+ consecutive steps) | 8/40 | 6/40 | 2 | 0 |
| Goal held with contact in the terminal window | 4/40 | 2/40 | 4 | 2 |
| Terminal if both ever strict | 15/18 | 17/18 | 1 | 3 |
| Terminal if both passed strict20 | 14/17 | 16/17 | 1 | 3 |

Source tasks with at least one joint strict20 pass: 6/8.

Control: strict20 / followed 23/24; later lost / strict20 3/23.

Intervention: strict20 / followed 23/23; later lost / strict20 2/23.

Motion not observed.

Follow-up subsets are selected by outcomes. No opportunities means no rate. A path requires same-attempt transport and three clear steps on that target, not intentional release. No causal attribution or ranking.
