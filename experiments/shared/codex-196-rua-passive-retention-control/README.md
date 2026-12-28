# Did the first placement fail just because time passed?

[Protocol](../2026-12-28-codex-196-rua-passive-retention-control.md) · [Frozen pairs](plan.json) · [Results](card.json) · [Direct control](../../../scripts/vla_diag_rua_hold.py) · [Active comparison](../codex-194-rua-ordered-learned-skills/README.md)

**All ten placements lost during the second skill survived the matched hold.** At the same 22 hand-backs, the active arm preserved the first placement throughout the next 280 ticks only four times, but it finished with that placement intact 12 times. Endpoints alone hide eight temporary interruptions of the local criterion.

## Hold the elapsed simulation time fixed

The parent panel selected 11 double requests at eight starts because each component passed separately. Both orders were run. We kept **every** ordered execution, not just the losses. The recorded active arm was not reissued. In the control we replayed the first 280 applied commands, checking the state stream, state at hand-back and all four per-tick placement and contact traces against that arm. We then sent 280 direct zero increments on the six arm channels and kept the exact last gripper command, including its sign. The world continued at 20 Hz for another 14 simulated seconds. Zero increments do not lock the robot or the objects.

| First placement after hand-back | Active: sentence / reverse | Direct hold: sentence / reverse |
|---|---:|---:|
| Eligible at hand-back | 11 / 11 | 11 / 11 |
| Satisfied at every later tick | 3 / 1 | 11 / 11 |
| Satisfied throughout the final ten ticks | 6 / 6 | 11 / 11 |
| Predicate throughout the final ten ticks | 6 / 6 | 11 / 11 |
| Direct receiver contact throughout the final ten ticks | 6 / 8 | 11 / 11 |
| Finger touched first target at least once after return | 8 / 8 | 0 / 0 |
| Second placement at end | 1 / 0 | 0 / 0 |
| Joint strict success | 0 / 0 | 0 / 0 |

Each ordered execution contributes to one paired cell: **12 retained in both arms, zero only during active control, ten only under hold, zero lost in both**. A local placement requires the native predicate, direct receiver support and no finger on that target. Check ten ticks ending at 280 and 560; continuous retention instead requires all ticks 281–560. A brief touch alone can interrupt this criterion. Nine of the ten active losses and seven of the 12 active retentions had later finger contact. That observation does not establish event order, collision causality or the model's intent.

This contrasts two specific command streams. It rules out inevitable drift over this interval under the specified hold on these starts. It does **not** show that holding solves the second request, that an agent knew when to intervene, or that the 22 orders are independent tasks. These are new physical controls, not new policy runs. There were no new camera or model queries. Do not compare the CPU replay wall time to the active model's latency.

## Recount

From the repository root, Python 3.10+, NumPy and Pillow:

```sh
D=experiments/shared/codex-196-rua-passive-retention-control
python "$D/card196.py"
python -m unittest discover -s "$D"
python scripts/vla_diag_rua_audit.py --fairness
```

The first two controls are part of the 22. Each control used 28 ten-tick replay grants followed by 28 direct blocks on a single 560-tick budget. All 22 motion and state streams passed an independent CPU process replay. The public recount checks the receipts and rebuilds the event counts. It cannot regenerate private action arrays from their hashes. For your own paired skill runs, start with the [portable event scorer](../codex-195-rua-retention-interface/README.md).
