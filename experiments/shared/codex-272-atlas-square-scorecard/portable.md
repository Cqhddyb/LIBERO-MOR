# Destination square / 两件物品、两个容器、四条指令

**Candidate tasks for host development, not a leaderboard.** Every included start has four CPU geometry demonstrations with the same reset evidence. This archive has no validated camera admission, policy scores, simulator assets or weights. An archive does not include permission to re-run an existing ticket. Never give the manifest, request metadata, local event codes or the BDDL file to a policy.

## Verify before opening tasks

Use Python 3.10+ and the standard library. Check the published ZIP digest before extraction and the independently published manifest digest after extraction, not a digest calculated from the files you are trying to verify. From a fresh extraction directory:

```sh
python -B -I -S vla_diag_destination_square_audit.py kit --pin MANIFEST_DIGEST
```

This checks identities and file bytes, not performance. Keep all generated files outside `kit/`. `synthetic.json` is only a wiring test on four pilot starts, not observations from this kit. `controls.json` counts positional labels from earlier CPU demonstrations. Neither file is new policy evidence.

## What to measure

* A and B refer to the first and second objects in the sentence. The **task imposes no order of execution**. `p` is the wooden tray, `r` the basket. `ap-bp` and `ar-br` pack both objects together. `ap-br` and `ar-bp` separate them. Each of four resets must reproduce the same state and camera inputs. Keep the evaluator's tensor and state channels private.
* Use the open benchmark code and your own compatible LIBERO assets. The reference for the reset digest is `gate264.observe` in `experiments/shared/codex-264-atlas-tabletop-sorting`: hash the canonical full handover evidence, **not** just the final simulator state. The reference uses 30 neutral ticks after reset. Obtain fresh raw 256×256 HWC RGB observations of front and wrist at this boundary, hash the actual bytes, and verify both views and visibility separately. Do not fill in expected reset hashes as observations. This release cannot attest to another host's geometry, camera validity or provenance.
* Freeze a protocol commitment (64 lowercase hexadecimal SHA-256) before running: checkpoint, interface, allowed modalities, instruction template, seeds, camera rules, clock, monitor implementation, resource limits and any action conversion. Keep the same commitment across the file. Give the policy only its allowed observations and the literal instruction. Execute 560 ticks at 20 Hz lockstep and verify physical replay independently. An incomplete or uncertain trial is not permission to resend.
* A trusted **evaluator**, not the policy, supplies a JSON array, one row per request in any order. No inferred zeros or shortened trajectories. Each row has **exactly** the following keys:

| Field | Content |
|---|---|
| `request` | The manifest request string, with the concrete goal suffix |
| `protocol` | The precommitted protocol digest |
| `reset`, `front`, `wrist` | Independently measured SHA-256 strings as above |
| `atoms` | Four 560-digit strings keyed by `ap`, `ar`, `bp`, `br`, including unrequested pairs. Add 1 for the native containment predicate and 2 for direct contact with that bin. |
| `fingers` | Five 560-digit strings keyed by `a`, `b`, `p`, `r`, `cup` (the bystander). Bit 1 is the first finger, bit 2 the second, 3 both. |

```sh
python -B -I -S vla_diag_destination_square_audit.py kit --pin MANIFEST_DIGEST --protocol PROTOCOL_DIGEST --ledger my-events.json
```

## Reading the result

`strict_rate` uses the two requested native predicates over every one of the last ten ticks, with **no** monitored finger contact. The coverage histogram counts starts, not individual successes. `semantic_macro` weights each distinct grounded predicate set equally rather than weighting starts. Do not compare this selected feasibility subset directly to a panel on different starts.

For each axis (A or B), there are two edges per start, read from tray to basket. Local placement requires native truth and direct bin contact at all ten terminal ticks, no contact on the target by a finger and no opposite-bin truth in that window. `follows`, `reverse`, `same_tray` and `same_basket` require unambiguous placement on both runs. `unresolved` includes incomplete placements, not just wrong choices. `fixed_correct` checks the other object at **both** endpoints. `follow_and_preserve` requires both. `strict_both` is a different joint criterion. Edges share requests and are not independent replications. Changing a destination changes geometry as well as language. These counts alone do not show reasoning, architecture defects or training novelty.

**中文速查**：先验证文件，再核真实重置和双相机，最后用独立裁判记录完整事件。`any_success` 看多少起点至少会一条，`all_four` 看多少起点四种去向都能做。`follows` 看被改的物件跟没跟着改，`fixed_correct` 看另一件是否两次均正确。`unresolved` 单列，不把没放好直接判成选错。此包只提供有物理见证的候选题、文件检查与离线事件评分，不含模型实测或相机准入；`official_policy_score` 始终为空。
