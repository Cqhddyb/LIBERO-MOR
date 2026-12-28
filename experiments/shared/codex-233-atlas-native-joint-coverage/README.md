# How much of Atlas Joint has native policy evidence?

[Registration, failed gate and analysis amendment](../2026-12-29-codex-233-atlas-native-joint-coverage.md) · [Compiler](../codex-231-atlas-joint-catalog/README.md) · [Native evidence](native.json.gz) · [Pilot](pilot.json) · [Full audit](full.json) · [Portable CLI](../../../scripts/vla_diag_atlas_joint_coverage.py)

**Do not claim a score on 680 requests.** In the snapshot at `f844d46`, 424 requests have a native result from at least one of the two policies. Both have results for 412. Only 410 belong to completed panels. At 330 of those 410 requests, the policy handover and the earlier privileged demonstration do **not** have the same state hashes. The exact-witness result is withheld, not recalculated on the surviving 80.

**Later evidence, not a change to this snapshot:** [new controls at the native starts](../codex-234-atlas-native-reset-witness/README.md) witnessed both goals on all 330 mismatches. The original parity check below must still reject these historical hashes.

## Three different levels of matching

| Catalog layer | Design requests | TBD-VLA | MolmoAct2 | Both models | Both also match the witness reset |
|---|---:|---:|---:|---:|---:|
| Original four workspaces | 336 | 330 | 330 | 330 | 0 |
| Lower workspaces | 164 | 80 | 80 | 80 | 80 |
| Both objects to one receiver, incomplete | 74 | 14 | 2 | 2 | 2 |
| Tray and basket, separate receivers | 106 | 0 | 0 | 0 | 0 |
| **Total** | **680** | **424** | **412** | **412** | **82** |

1. **Design.** Each join verifies request ID, BDDL bytes, instruction, seed, start ID and goal conjunction. The evaluator reconstructs the policy-specific key with checkpoint, adapter, reset seed, clean condition and 560-tick lockstep budget. A matching design alone does not imply identical simulated states.
2. **Native-to-native.** A common start must have identical reset trace, handover state and both initial camera digests for the two policies and the registered requests. The native runs have per-episode physical replay checks. Their inference blocks are 12 actions for TBD-VLA and 10 for MolmoAct2. Runtime and causal comparisons are out of scope.
3. **Native-to-witness.** Compare both simulator state hashes to the earlier geometric controller, not just its task ID. Among the 424 with any results, 94 match both hashes. For the 330 original-workspace requests, both hashes differ. The mismatch first appeared in the eight-request pilot. It rules out a claim of byte equality; it does not measure physical distance, identify a cause or prove infeasibility. Do not transfer a controller success to another physical start.

The 836 model–request records represent 213 starts and 194 goal conjunctions in the union. The intersection covers 206 starts and 182 conjunctions. Of the 256 requests with no record from either model, six failed the prior camera admission, 60 belong to the existing [incomplete registration](../codex-222-atlas-pack-policies/README.md), and 190 have no native registration here (84 lower and 106 sorting). An additional 12 have TBD-VLA receipts but still belong to the same MolmoAct2 queue. The file is historical, not a live inventory or a launch list.

## Native-only diagnostic, not a witness-matched score

The two policies have matching physical inputs on all **410 completed split-goal requests**, on 205 starts in six workspaces. These are the [initial](../codex-174-atlas-molmo-components/README.md), [complementary](../codex-182-atlas-molmo-workspaces/README.md) and [lower](../codex-191-atlas-low-second-policy/README.md) panels, not new trajectories. Each start has two opposing assignments. No incomplete panel, scripted controller or single-object trial contributes.

| Event | TBD-VLA: requests / 410 | MolmoAct2: requests / 410 | Both on same request | Equal weight per goal: TBD / Molmo |
|---|---:|---:|---:|---:|
| Strict joint completion | 0 | 0 | 0 | 0% / 0% |
| Tolerant joint completion | 0 | 0 | 0 | 0% / 0% |
| First pass | 0 | 0 | 0 | 0% / 0% |
| At least one requested placement at any time | 78 | 150 | 45 | 17.96% / 37.59% |
| At least one at the end | 65 | 142 | 36 | 14.58% / 35.79% |
| Had one, ended with neither | 13 | 8 | 1 | 3.38% / 1.81% |

A local placement needs ten consecutive ticks with the requested predicate, direct support and no finger contact on that target. It is **not a weak joint success**. Having one placement at the end does not imply the first one was preserved uninterrupted or that it is the same object. Of the requests with a local placement, 13/78 and 8/150 ended with neither. Tolerant completion still requires both goals, release and minimal collateral effect. Strict requires both goals with no monitored finger contact over the last ten ticks. Neither requires any particular transfer order.

We averaged the per-goal rates over 180 distinct conjunctions of physical predicates, not their short codes. Of these, **160** were observed in two or more workspaces. For the final local event, TBD-VLA achieved it in none / some / all tested workspaces on **108 / 52 / 0** goals. MolmoAct2 did so on **81 / 45 / 34**. This event can involve different objects in different settings. These selected contexts are not independent draws. The change of workspace can also change layout and robot-relative geometry. This is not a zero-shot or training-exposure claim.

## Recompute and reuse

From the repository root with Python 3.10+. Choose a fresh directory. The first two commands need only the standard library. They check evidence digests and recount the export, not the authenticity of the simulator. The source rebuild additionally requires NumPy and Pillow. It verifies the original receipts without simulation or policy inference.

```sh
D=experiments/shared/codex-233-atlas-native-joint-coverage
python -I -S scripts/vla_diag_atlas_joint_coverage.py --out native-coverage
python -I -S "$D/audit233.py" full --folder native-coverage
python "$D/source233.py"
python -m unittest discover -s "$D"
```

`--require-witness-parity` is expected to **refuse** this snapshot. `requests.json` is evaluator-only. Look up the catalog's `request_id` in `request`; inspect `witness_match`, `native_input` and each model's `status`. `raw` and `replay` are digests, not actions. Missing events are null. Never provide this inventory to the model or interpret a missing record as permission to execute a ticket.

For your own complete panel, `breadth(observations)` accepts `(semantic_id, workspace, passed)` triples. Supply one independently verified boolean per goal and workspace. Duplicate cells and missing verdicts are rejected. Verify the roster and eligibility before calling it; it cannot detect an entirely omitted cell. The result gives request counts, an exact rational macro-average, and three-way counts restricted to goals observed in multiple workspaces.
