# Actuated drawer and stove checks: engineering set only

[Registration and all changes](../2026-12-28-codex-155-atlas-fixture-commissioning.md) · [Eight handovers](resets.json) · [Recount](audit155.py)

A visible handle and a stable reset do not tell us whether an ordinary arm command can operate the fixture. This development set uses **six starts on one work surface**, different from all twelve [inward-facing evaluation starts](../codex-144-atlas-inward-fixtures/README.md). Two stove instructions share starts with drawer instructions. The controller reads privileged collision geometry at handover and tracks waypoints from the gripper pose. It cannot be a scored agent or a skill given to an agent. The only actuation is the normalized seven-dimensional native command. No state, physics or task edits are made to obtain a pass.

## All 17 attempts, including failures

A number is the first tick completing a three-tick run of truth, for a motion that also passed the full check. **No** means an attempted control failed the check. A dash means no new motion was issued. Changes use feedback from earlier trials. These columns are not comparable success rates.

| Operation | [v1](v1.json) | [v2](v2.json) | [v3](v3.json) | [v4](v4.json) |
|---|---:|---:|---:|---:|
| Open upper | 199 | — | — | — |
| Open middle | No | No | No | No |
| Open lower | No | No | No | 204 |
| Close upper | 182 | — | — | — |
| Close middle | No | 185 | — | — |
| Close lower | No | No | 186 | — |
| Stove on | 150 | — | — | — |
| Stove off | 165 | — | — | — |

All attempts ran 280 ticks at 20 Hz on CPU. We check the simulator predicate against joint thresholds, require contact on the **specified moving part** by the start of its first stable run, and require both success and a withdrawn robot over the final ten sampled ticks. No unrequested drawer may move more than 10 mm, or the knob more than 0.1 rad. The bystander must stay within 10 mm, 10° and two contact ticks. Contact is sampled at control ticks, not every substep. This is a fixture check, not Core strict20.

In v1, the lower-opening attempt touched the middle drawer for 48 ticks but never touched its target. In v4 it touched the middle for 19 ticks and the lower for 103, opened the lower and did not move the middle past the excursion threshold. A contact flag alone misses that difference.

For the two v4 starts the additional handover inspection found [four negative distances](internal1.json) between the requested middle drawer and its cabinet (minimum −1.271 mm) and [no such contacts](internal2.json) at the lower-opening start. Each entry is `[part, part, distance_m]`, with base −1, upper 0, middle 1 and lower 2. This is a check for initial overlap, not proof of why opening failed. We stopped at the registered cap, including the unresolved middle-opening case. Neither a failed controller nor a negative distance proves impossibility.

## Verify without simulation

From the repository root with Python 3.10+ and NumPy:

```sh
D=experiments/shared/codex-155-atlas-fixture-commissioning
python "$D/audit155.py"
python -m unittest discover -s "$D"
```

The audit validates the request roster, exact handovers, controller versions, compact events and published file identities. It does not replay physics. To reproduce in a **fresh** directory on the [reference CPU stack](../codex-143-atlas-fixture-quartets/README.md), the corresponding code revisions are `ea2806e` (`dev155.py --measure NEW_DIR`), then `24bf732`, `d702e1d`, `33347c9`, `aef47fa` (`run155.py --measure NEW_DIR` for v1–v4 respectively). The current runner deliberately does not submit old versions. Never aggregate this engineering set with policy trials.
