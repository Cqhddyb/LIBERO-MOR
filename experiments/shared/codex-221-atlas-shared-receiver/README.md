# Two objects, one receiver

Can a second placement disturb the first? The previous [two-way controls](../codex-189-atlas-low-robot-witness/README.md) split two objects between a plate and a receiver. Here **both** must go into the same basket or wooden tray. The robot gets 560 ticks at 20 Hz, with no reset or state edit between placements.

This is a **feasibility test**, not a policy success rate. All 82 starts reuse existing scenes, layout, seed and reset history. The 61 distinct new conjunctions are disjoint from the earlier 210 predicate sets. A privileged controller demonstrated 58 of the 61 on at least one workspace. **New scenes: 0. New policy trials: 0.** Do not append these controls to the model leaderboard.

## Verify and export

Run from the repository root, with Python 3.10 or later. The first command checks the frozen source links, regenerated objectives, receipts and card. The second independently recounts the compact evidence without the scorer or simulator. Neither runs the robot.

```sh
python experiments/shared/codex-221-atlas-shared-receiver/card221.py
python -I -S experiments/shared/codex-221-atlas-shared-receiver/independent221.py
python -m unittest discover -s experiments/shared/codex-221-atlas-shared-receiver
python experiments/shared/codex-221-atlas-shared-receiver/card221.py --out NEW_DIR
```

Use a **new** directory. The export includes only the 74 witnessed requests, with evaluator-only BDDL, metadata and a manifest binding each request to its reset and witness. Generating a task with [the compiler](../../../scripts/vla_diag_atlas_pack.py) alone produces a candidate, not a verified task. Give the policy only the instruction and authorized observations, never the manifest, BDDL or evaluator traces.

For an independent physical replication, use an isolated checkout of the pre-dispatch freeze `68713d1`, matching assets (130 digests), numerical stack and a fresh private run directory. The completed checkout deliberately refuses to reissue existing batches. Offline recounting does not verify raw physics by itself.

## What the controls establish

| Workspace | Receiver | Starts | Strict | Tolerant | Witnessed |
|---|---|---:|---:|---:|---:|
| Coffee table | Basket | 10 | 7 | 7 | 7 |
| Coffee table | Wooden tray | 12 | 11 | 11 | 11 |
| Floor | Basket | 30 | 27 | 27 | 26 |
| Floor | Wooden tray | 30 | 30 | 30 | 30 |
| **Total** | | **82** | **75** | **75** | **74** |

All 82 generated objectives passed native parsing. All 82 controls were replayed by independent CPU processes (45,920 ticks per pass). Both objects were gripped, lifted and transported in 81 runs. `strict20` held in 75/75 runs with follow-up; `other_run3` occurred in 0/82. Of 21 conjunctions shared across workspaces, 16 were witnessed on both, two on one only and three on neither. Unconfirmed indices (zero-based) are 10, 11, 12, 14, 26, 47, 48 and 52. No retries or substitutions. Missing a witness is not proof of impossibility.

For a new policy, call `score(scene_id, streams)` in [the scorer](../../../scripts/vla_diag_atlas_pack_score.py). The two goals may be completed **in either order**. `witness()` adds ordered grip, lift and transport checks for the privileged controller only. A witness also requires both predicates, both direct receiver contacts and no finger contact with either object throughout the final ten ticks, with no wrong-plate goal in that window.

Each per-object digit encodes the native predicate (bit 0) and direct receiver contact (bit 1). At index 47, milk and a porcelain mug, the second object ends with `1111111111`: the native goal holds without direct basket contact. This is a strict success but not a witness; indirect support is not ruled out. At index 48, milk and a red coffee mug, `2222222222` means direct contact without the native goal. Contact alone is not placement.

## Retention during the second move

The first object met its own placement, contact and release checks on ticks 271–280 in 79 runs. **79/79** also met them on ticks 551–560. In 6/79 there was a temporary gap (14 ticks total). In every case only direct receiver contact was interrupted: the predicate never failed and the fingers did not touch that object again. This is not evidence of six dropped objects. The exploratory breakdown, added after the pilot, gives 3/75 such gaps over seven ticks outside the pilot. Gripping the second object does not count against release of the first.

See [the registration and audit log](../2026-12-28-codex-221-atlas-shared-receiver.md), [frozen roster](plan.json) and [aggregate card](card.json).
