# Can two proven placements be delegated in sequence?

[Registration](../2026-12-28-codex-194-rua-ordered-learned-skills.md) · [Roster](plan.json) · [Receipts and results](card.json) · [Live host](../../../scripts/vla_diag_rua_ordered.py) · [Score your own paired traces](../codex-195-rua-retention-interface/README.md)

**First placement at hand-back: 22/22. Still placed at the end: 12/22. Second placement at the end: 1/22. Both: 0/22.** In this panel, a planner choosing between the two tested orders has no strict winning choice on any of the 11 instructions. That is a limitation of the available branches, not a failed planner evaluation.

## What the controls establish

Across [174](../codex-174-atlas-molmo-components/README.md) and [182](../codex-182-atlas-molmo-workspaces/README.md), **11 of 330** joint instructions had two independently successful strict single controls at the same start. We included all 11 from eight physical starts in three workspaces. The native joint verdict was not a filter; the existing jointly worded policy failed all 11. The [low-workspace extension](../codex-191-atlas-low-second-policy/README.md) has no qualifying opportunity and is not part of this panel. The sample is conditioned on demonstrated capabilities, not representative of the full benchmark.

We issued both orders under **the same joint physical goal**. MolmoAct2 received only each active subinstruction, current dual RGB, end-effector position, quaternion and gripper state. Each 560-tick episode reset the model once, not between skills. Each ten-action block used a fresh query from the current observation and a one-use grant. No physical reset, extra ticks, replayed policy prefix, state edit, or controller identity change at 280. The order and boundary were supplied by the host. This is not autonomous delegation.

| Unit: an ordered execution | Sentence order | Reverse order | Combined |
|---|---:|---:|---:|
| First locally complete at tick 280 | 11 | 11 | 22 |
| First still complete at tick 560 | 6 | 6 | 12 |
| Only first complete at 560 | 6 | 6 | 12 |
| Only second complete at 560 | 1 | 0 | 1 |
| Neither complete at 560 | 4 | 5 | 9 |
| Both locally complete at 560 | 0 | 0 | 0 |
| Global strict / tolerant / first pass | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |

A local placement requires ten consecutive ticks with the requested predicate, direct support from the receiver and no finger contact on that target. Retention compares the windows ending at 280 and 560; it does not require uninterrupted support between them. For two instructions both orders lost the respective first target, three lost it in sentence order only, three in reverse only and three in neither. Swapping order changes **which** target is first. Counts are paired, not 22 independent instructions.

The 22 first segments each reproduced the matching single-control command and state streams and terminal state. The environment and the worker's random stream have advanced by the second command. The outcomes do not by themselves distinguish a changed start, sampling history, training coverage or model architecture. The one case with a second placement also lost the first. No tested order solved the conjunction; this says nothing about a different timing, additional skill, recovery action or controller.

## Operational checks

There were 12,320 physical ticks, 1,232 fresh policy calls, and **1,232/1,232** block grants returned. In 1,210 returns the host still had physical ticks; 22 were terminal. These are 22 executions, not 1,232 tasks. The wall limit was 180 s per execution. Summed lockstep clocks were 616 simulated seconds and 1,090.828 wall seconds, **including** 855.752 s waiting on the policy. The separate through-acknowledgement host clock overlapped those intervals. These sums are not real-time deployment performance.

Both device boundary checks and a separate CPU replay of all physical commands, states, placements and clock evidence passed on 22/22. The first pair counts once. Only compact evidence is public; the following checks do not regenerate private commands or observations. From the repository root, use Python 3.10+, NumPy and Pillow:

```sh
D=experiments/shared/codex-194-rua-ordered-learned-skills
python "$D/card194.py"
python -m unittest discover -s "$D"
python scripts/vla_diag_rua_audit.py --fairness
```
