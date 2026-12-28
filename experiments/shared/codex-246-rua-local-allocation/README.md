# Does the supervisor spend its retry budget on the right return?

[Registration](../2026-12-29-codex-246-rua-local-allocation.md) · [Frozen allocation](full.json) · [Standalone tool](../../../scripts/vla_diag_rua_local_allocation.py)

A policy that always switches may do well simply because the alternative skill is better. To test allocation, **keep the counts of HOLD, controller A and controller B fixed**, then ask how well other assignments of the same actions would do. Resolve SAME and SWITCH **before** reassigning. Never transfer the original motion or endpoint: use the receiving history's own measured branch.

| Control | Fixed within each group | What it cannot establish |
|---|---|---|
| `source_instruction` (primary) | First controller and exact visible instruction, even punctuation | Differences may depend on any other available context. This is not proof of visual understanding. |
| `within_start` | Initial physical state and requested goal, comparing the two first-controller histories | An always-SWITCH rule can benefit even if it never responds to feedback. |

These controls fix the number of lower-level queries, not hardware time or upper-level decisions. If every member of a group gets the same concrete action, there is no alternative assignment. This includes singleton groups. Do not interpret a lack of opportunities as a zero effect.

## Recount the allocations, without new physical outcomes

```sh
D=experiments/shared/codex-246-rua-local-allocation
python -B -I -S "$D/design246.py" full
python -B -I -S "$D/independent246.py"
python -B -I -S -m unittest discover -s "$D"
```

At 63 starts (126 hand-backs, 25 distinct instructions), the six-vote rule gives:

| Supervisor | HOLD / A / B | Required lower-level queries | Variable returns at fixed source and instruction | Variable returns at fixed start |
|---|---:|---:|---:|---:|
| 2B | 126 / 0 / 0 | 0 | 0/126 | 0/126 |
| 8B | 55 / 33 / 38 | 1,856 | 65/126 | 84/126 |

A = TBD-VLA (24 queries), B = MolmoAct2 (28). **65 is not a count of retries or recoveries.** It is the number of returns in the 21 of 50 source–instruction groups with more than one concrete decision. After omitting six starts overlapping prior work, that number is 52/114, with 1,776 required queries for 8B. This is a nested sensitivity check, not another experiment. The two 2B single menus that always switch have zero variable returns under the primary control but 126/126 under the second. All seven rules remain in the report. The 68-start score stays withheld. No executed cost, success difference or online claim follows from this design check.

## Apply both controls to another supervisor

1. Use the [paired hand-back format](../codex-202-rua-matched-retry/README.md#run-on-your-own-data) for `plan.json` and `starts.json`, plus the [menu format](../codex-240-rua-retry-cost/README.md#use-a-new-supervisor) for `choices.json`. The evaluator supplies `instructions.json`, a map from every parent motion digest to the exact visible instruction. The two histories in one start must share it. Store the printed `pin` independently before inspecting outcomes. The `freeze` command reads no branch results.
2. Supply all independent terminal receipts in `branches.json` only after verification. Use Python 3.10+ and the standard library. No model or simulator is required for this calculation.

```sh
V=scripts/vla_diag_rua_local_allocation.py
python -B -I -S "$V" freeze my-panel
python -B -I -S "$V" score my-panel --pin "$PIN"
```

For each group of size n, assignment count c for a concrete action and observed success on w branches for that action, the expected number of wins from this action is c × w / n. Sum over actions and groups. Each admissible permutation, including the original, has equal weight. Apply the same calculation to rescues and losses against HOLD. `uniform` and `excess` (observed minus uniform) are `[numerator, denominator]` in **counts**, not rates, p-values or a second set of trials. `all` includes the fixed groups, `variable` excludes them. The excess count agrees between the two; their rate denominators need not agree. With no variable groups `variable` and `excess` are null. An invalid response withholds the affected menu. A missing branch or changed pairing rejects the run.
