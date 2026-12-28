# Same low workspaces, different successful requests

[Registration](../2026-12-28-codex-191-atlas-low-second-policy.md) · [TBD-VLA roster](plan.json) · [TBD-VLA receipt](card.json) · [Matched comparison](paired.json) · [MolmoAct2](../codex-190-atlas-low-policy-panel/README.md)

**Of 160 matched single-object requests, MolmoAct2 passed 19 and TBD-VLA passed 15, but only three passed for both.** The difference in totals is four; the number of requests that changed verdict is 28. Neither policy passed a full dual assignment. These are control results on one selected set, not a leaderboard over independent draws.

| Single-object measure | Both | MolmoAct2 only | TBD-VLA only | Neither |
|---|---:|---:|---:|---:|
| Strict | 3 | 16 | 12 | 129 |
| Tolerant | 4 | 15 | 11 | 130 |
| First pass | 1 | 9 | 4 | 146 |
| Stable grasp | 20 | 47 | 41 | 52 |

## Recount

```sh
D=experiments/shared/codex-191-atlas-low-second-policy
python "$D/card191.py"
python "$D/card191.py" --pair
python -m unittest discover -s "$D"
```

From the repository root with Python 3.10+, NumPy and Pillow. No model or simulator needed. The commands verify public evidence, not the unpublished command arrays themselves. In the original runs every trial passed a separate CPU replay of the complete commands, physical states and events. Devices were checked at the start and end of each trial. The two pilots are part of their respective 240 trials, not additional measurements. No outcome was used to select the second policy's panel.

## Which part failed?

Each row uses the same ten object pairs. Each pair has four single requests and two opposing dual assignments. There is a plate plus the indicated second receiver. Both assignments have [physical witnesses](../codex-189-atlas-low-robot-witness/README.md). All values are **MolmoAct2 / TBD-VLA** counts, not fractions comparing independent populations.

| Workspace, second receiver | Single strict (40) | Single tolerant (40) | First pass (40) | Dual: grasp (20) | Dual: exactly one local placement at end (20) |
|---|---:|---:|---:|---:|---:|
| Coffee table, basket | 2 / 2 | 2 / 2 | 0 / 1 | 16 / 3 | 5 / 0 |
| Coffee table, wooden tray | 5 / 3 | 5 / 2 | 0 / 0 | 13 / 2 | 9 / 1 |
| Floor, basket | 6 / 5 | 6 / 6 | 4 / 2 | 16 / 20 | 5 / 5 |
| Floor, wooden tray | 6 / 5 | 6 / 5 | 6 / 2 | 17 / 20 | 7 / 9 |

* **Dual assignments:** 0/80 strict and 0/80 tolerant for both. A requested placement with sustained support and release at the end occurred in 26/80 and 15/80 respectively. This is progress, not fractional SR. For TBD-VLA, a stable grasp of at least one target occurred in 5/40 on the coffee table and 40/40 on the floor. Across 80 assignments, neither model had **any** case where it passed both single controls independently at that start. These failures cannot isolate a deficit in composition. Geometry and views both vary by workspace.
* **TBD-VLA single requests:** 89 no target touch, ten touch without grasp, 39 grasp without ever reaching strict, seven reached strict then lost it and 15 ended strict. Of 22 that ever reached strict, 20 allowed a 20-tick follow-up; 16/20 maintained it. The 15 strict successes cover 15 starts and eight single meanings. Among 80 coffee table–floor comparisons: one passed both, four coffee table only, nine floor only, 66 neither.
* **TBD-VLA quality:** Strict and tolerant both count 15, but share 14. Five passed on the first attempt. Among tolerant successes, nine had extra close segments, five a verified regrasp and none a light brush. Tags can overlap. On the full single panel, 56/160 recorded three consecutive bystander finger-contact ticks. A contact by itself does not determine collateral impact.
* **Exploratory placements:** In 160 single episodes the supported end location matched the request 20 times; wrong object only 12, wrong receiver only eight, both wrong two, multiple zero, none 118. Excluding the pilot object pair across all four cells leaves 144 with counts 20, 10, 8, 1, 0 and 105. Supported location is not a verified release or a reading of intent.

## Time and distinct inventory

Both use 20 Hz lockstep (280 or 560 ticks), 89,600 ticks per model. TBD-VLA made 7,600 native calls on a 12-tick schedule. Its 4,480 simulated seconds took 3,532.643 summed episode wall seconds, **including** 1,954.677 seconds blocked. MolmoAct2 made 8,960 calls on a 10-tick schedule, taking 7,730.155 wall seconds including 6,134.719 blocked. A negative wall-minus-sim gap does not mean zero waiting. These are neither continuously advancing deployment speeds nor isolated effects of architecture.

The two evaluations add **240**, not 480, distinct requests to the [previous clean inventory](../codex-182-atlas-molmo-workspaces/README.md#coverage-not-a-new-task-count). The union now has **1,254 requests**, **1,238 graph–assignment combinations**, **211 starts**, **207 graphs**, **six workspaces**, **210 goal predicate sets** and **2,504 policy–request records**. They are separate counts. The low extension uses 58 existing meanings; it adds zero new ones. It does not establish training-set novelty or a comparison to another benchmark's count of scenes.
