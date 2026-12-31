# A task can pass every condition without passing them on the same start

[Study log](../2026-12-31-codex-344-core-overlap.md) · [Read your own policy](../../../scripts/vla_diag_core_overlap.py) · [Every task and slot](cards.json) · [Independent arithmetic](audit344.py)

**中文**：TBD-VLA 在同一组 40 个初态上，干净、遮背景、遮目标分别完成 26、26、25 次。看起来相差很小，但三种条件都通过的初态只有 **14/40**。如果只问每种条件是否各成功过一次，有 **7/8** 个源任务符合；要求在同一个初态编号上三种条件都成功，只剩 **4/8**。这是三次独立执行的交集，不是给机器人同时加了两种扰动。

**Three real examples from that panel.** `1` means strict terminal success. Read **down a column** to compare the same initial slot. In the milk task every pair of conditions has at least one success in common, yet no slot passes all three.

| Task | Condition | Slot 0 | 1 | 2 | 3 | 4 |
|---|---|:---:|:---:|:---:|:---:|:---:|
| Milk | Clean | 0 | 1 | 0 | 1 | 0 |
| | Background | 1 | 0 | 0 | 1 | 0 |
| | Target | 1 | 1 | 1 | 0 | 1 |
| Top drawer and bowl | Clean | 0 | 0 | 1 | 0 | 0 |
| | Background | 1 | 0 | 0 | 0 | 1 |
| | Target | 1 | 0 | 0 | 1 | 1 |
| Mug, microwave and close | Clean | 0 | 1 | 0 | 1 | 1 |
| | Background | 1 | 0 | 0 | 0 | 0 |
| | Target | 0 | 0 | 1 | 1 | 0 |

For these three tasks every condition passed somewhere but the intersection was empty. On all eight tasks, counts by condition within each task permit **12–18** common successes; the individual records establish 14. Of the 26 clean successes, 14 also passed both mask runs. Four tasks have at least two common slots; only one passes all five.

## Try it on a new policy

Run a full [local Core evaluation](../../../docs/vla_diag_quickstart.md). Keep the original directory unchanged. From the source checkout with Python 3.10+ and NumPy:

```sh
python -B -I scripts/vla_diag_core_overlap.py --out "$MY_COMPLETED_CORE_DIR" --text
```

Omit `--text` for JSON. The reader first runs the original self-check verifier, including ledger, replay, event and card checks. The two-episode smoke test cannot establish coverage. For any missing consumed condition, stop. For a declared non-consuming modality (`NC`), withhold the affected **whole** comparison instead of granting a shorter test. Keep the separate smaller tables for everyone eligible. No policy or simulator is called. Verification checks the evidence supplied, not who produced it.

## How to read the report

Each source task has five initial slots, not five retries. A five-character string is in slot order 0–4. For example, consider the following **synthetic** strict outcomes for clean, A, and B:

| Same totals in each condition | Clean | A | B | Slots passing all three |
|---|---|---|---|---|
| Aligned | `11100` | `11100` | `11100` | `11100` (3/5) |
| Disjoint | `11100` | `10011` | `01110` | `00000` (0/5) |

Both tasks pass each condition somewhere. Only the first has any one slot passing every condition. For *k* conditions with counts *nᵢ* on the same five slots, between `max(0, sum(nᵢ) − 5(k−1))` and `min(nᵢ)` slots can pass all conditions. These are **logical bounds, not confidence intervals**. Apply them per task and then add. The measured intersection uses the actual slots. `joint_given_clean` divides it by clean successes on this panel only, or returns null if none. `joint_at_least_1_to_5` counts tasks reaching each threshold.

| Panel | Conditions in order after clean | What it does **not** establish |
|---|---|---|
| `physical` | Assigned approach displacement, grasp slip | Delivered pushes, confirmed drops or success after a confirmed drop |
| `mask_control` | Matched-area background mask, target mask | Identical pixels after trajectories diverge |
| `all_sensors` | Both masks, wrist blackout, proprioceptive offset | A combined intervention or comparable scores for models missing a channel |
| `occlusion` | Target mask, transient target occlusion | That memory alone explains a difference |
| `changed_request` | Original B, swapped A, swapped B (clean is original A) | Invariance to a new goal, first-grasp behavior or language understanding |

These are different runs on matching task and initialization IDs. The swap changes the physical arrangement by design. The clean task was not repeated after each intervention. Do not add panels: some trajectories count in several diagnostics.

## Frozen examples

Each cell reports **common slots (tasks passing each condition somewhere → tasks passing all on a common slot)**. Denominators in the headers are slots / tasks. `NC` means no comparison, not zero. These tasks and schedules are fixed, not those that happened to pass on clean runs.

| Native policy | Physical 40 / 8 | Mask control 40 / 8 | All sensors 40 / 8 | Occlusion 15 / 3 | Changed request 25 / 5 |
|---|---|---|---|---|---|
| OpenVLA-OFT | 1 (2→1) | 3 (3→1) | 0 (0→0) | 0 (0→0) | 0 (0→0) |
| π0.5 | 14 (6→6) | 22 (8→8) | NC | 3 (3→2) | 1 (2→1) |
| UniVLA | 0 (1→0) | 0 (0→0) | NC | 0 (0→0) | 0 (2→0) |
| GR00T-N1.7-LIBERO | 3 (3→2) | 13 (4→4) | 0 (0→0) | 1 (1→1) | 0 (0→0) |
| CogACT-Libero | 6 (3→3) | 0 (0→0) | NC | 0 (0→0) | 0 (1→0) |
| pi0-fast | 18 (7→7) | 21 (7→6) | 0 (0→0) | 5 (1→1) | 0 (0→0) |
| SmolVLA | 0 (0→0) | 12 (5→4) | 0 (0→0) | 3 (1→1) | 0 (0→0) |
| INTACT-zero | 0 (0→0) | 18 (8→7) | NC | 2 (2→2) | NC |
| TBD-VLA | 11 (6→6) | 14 (7→4) | 2 (2→1) | 2 (2→2) | 0 (0→0) |
| MolmoAct2-LIBERO | 20 (7→6) | 24 (7→6) | 0 (1→0) | 4 (2→1) | 7 (3→3) |

**How repeated success and breadth differ:** on the three tasks with both types of occlusion, pi0-fast's five common successes were all five slots of a single task. MolmoAct2's four were spread across two. π0.5's three were also spread across two. These 15 starts are not 15 independent tasks.

**Keep an unconsumed channel out of a comparison.** The all-sensors panel is available for six native policies. For MolmoAct2 on `goal_03_put_bowl_on_plate`, the five strict columns were `11111 / 11111 / 01111 / 10000 / 11111`. The only wrist-blackout pass is exactly the target-occlusion miss. The tasks with no shared slot are listed even if the clean score was perfect. An observed zero after a wrist blackout is not the same as a model that never used wrist images.

**Separate adapter check:** 03 had 0/40, 7/40, 0/40, 1/15 and 0/25 common slots in table order. Five tasks passed each mask condition somewhere; four had a shared success. Do not pool this row with the native results.

## Rebuild and audit

```sh
D=experiments/shared/codex-344-core-overlap
python -B -I "$D/recount344.py"
python -B -I -S "$D/audit344.py"
python -B -I -m unittest discover -s "$D"
```

The first reader verifies the [original ten-policy run](../codex-024-b3/README.md), its canonical release, the [pairing keys](../codex-081-full-process-core-paired-matrix/README.md) and the separate [external adapter projection](../codex-030-benchmark-execution/README.md). The independent reader intersects sets of task and slot IDs directly, without any production imports. The published native evidence covers 5,255 applicable records out of 5,600 scheduled, not ten identical sets of consumed modalities. The 560-record external example uses a different worker and RNG protocol; it is not an eleventh native policy. These are retrospective checks, not additional trials or population estimates.
