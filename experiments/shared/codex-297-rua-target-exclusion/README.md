# Can a router handle an unsupervised target without knowing its name?

[Study log](../2026-12-30-codex-297-rua-target-exclusion.md) · [Counts](card.json) · [Visibility decisions](coverage.json) · [Training proof](exposure.json) · [Grade a new answer log / 中文](portable.md) · [Kit digest](archive.json)

**Yes, if the other object is always familiar.** A nearest-neighbor rule that treats *every unfamiliar instruction identically* achieved 27/31 strict finishes for the withheld target in each training condition. It also handled **both instructions** on 27 of those 31 views. Yet when both objects had been withheld as targets, changing the requested name never changed the action. Neither trained memory solved both instructions at a single such start.

This is a calibration of the **test design**, not a result for a native policy. The original 48-start evaluation did not clear its visibility requirement. The following is a separately registered **partial audit** with 45 accepted starts and three explicit refusals. The complete score remains null.

## Change one instruction, then change the distractor

Use a single cached 96×96 distance image from the front camera and one sentence at a time. Both skills take 280 steps at 20 Hz, picking the object on one side of the workspace and carrying it to the wooden tray. Only the trusted low-level controller can use geometry. The upper level receives no masks, poses, scene keys, candidate names, earlier answers or test labels.

Two one-nearest-neighbor memories use the **same 16 training images**. The X memory receives only butter and milk as target instructions, the Y memory only chocolate pudding and black bowl. Every training frame shows one member of each group; one action label is stored per memory per frame. Both streams retrieved their own actions, made the first correct stable grasp and passed strict on 16/16 training controls. These are upper-level action labels, not joint trajectories used for training. No claim is made about any other training stage.

The [worker](../../../scripts/vla_diag_rua_target_switch.py) looks for neighbors with the exact same instruction. When no such instruction exists it searches all training images by full-frame L1 distance. **Copy** uses the neighbor's side as is. **Exclude** flips that side only for an unfamiliar instruction. It has no way to choose between two unfamiliar names. The two rules are read from one decision record. Each observation gets both requests, independently. The second table uses different pairs of objects from the first; do not interpret the between-table difference as a causal training effect.

| Mixed pairs: one supervised, one withheld | Supervised strict | Withheld strict | Both strict on the same image |
|---|---:|---:|---:|
| X, copy | 27/31 | 4/31 | 0/31 |
| X, exclude | 27/31 | 27/31 | 27/31 |
| Y, copy | 28/31 | 4/31 | 1/31 |
| Y, exclude | 28/31 | 27/31 | 27/31 |
| Correct side, privileged check | 31/31 | 31/31 | 31/31 |

| New pair: two objects with the same supervision status | Both sides selected correctly under both instructions | Both strict | Both strict if the host supplies the correct sides |
|---|---:|---:|---:|
| X, exclude, two withheld | 0/8 | 0/8 | 8/8 |
| Y, exclude, two withheld | 0/6 | 0/6 | 5/6 |
| X, exclude, two supervised | 5/6 | 4/6 | 5/6 |
| Y, exclude, two supervised | 6/8 | 6/8 | 8/8 |

With two withheld objects, X still earned 8/16 individual strict finishes and Y 5/12. All eight and six paired decisions, respectively, chose the same side twice. The privileged check is a separate physical control: the correctly selected skill grasped, lifted and transported the target 90/90 times but passed strict only 89/90. It passed the twenty-step follow-up on 89/89 **observable** attempts. This is why we score selection separately from physical completion. See the [event reader](read297.py) for the low-impact, follow-up and other-contact measures.

## What was observed and what was not

* The two work surfaces are kitchen and study. Validation uses new seeds, not new room meshes. Each object pair has two layouts and two validation seed batches on each surface. The two memories and both routing rules share the same physical evidence. Do not add their denominators.
* [The first refusal](visibility-stop.json) stopped the original validation before selection. An amended audit captured only the 31 remaining, never-issued views. Across 48 planned starts, three showed butter on just 11, 10 and 11 rays, below the fixed floor of 12 per object. We did not replace these starts. The refusals cover one mixed and two butter–milk starts. They are not plausibly random. The stage-only [exposure check](exposure297.py) applies to all 32 planned mixed pairs; it is **not** the camera gate at evaluation.
* With the three missing starts unresolved, the mixed-pair count for exclude lies between **27 and 28 of 32** for either memory. For two withheld objects it is **0/8** for X and **0 to 2 of 8** for Y. These are logical bounds, not confidence intervals. The small number of object pairs limits generalization. A new pair also changes the scene, so even a failure on a double holdout need not be a failure to understand words.
* Choices were frozen before measuring the held-out skill branches. Each accepted start contributed just two physical executions, not two per worker or rule. The 32 training and 90 accepted evaluation executions had independent action replays: 34,160 primary ticks plus the same number of replay ticks. This is a matched lookup against measured branches, **not** real-time inference or autonomous online manipulation.

## Recount without a GPU

```sh
D=experiments/shared/codex-297-rua-target-exclusion
python -B -I -S "$D/score297.py" verify
python -B -I -S "$D/exposure297.py" --export proof-new
python -B -I -S "$D/bundle297.py" RUA-Target-Exclusion-297.zip
# After extraction: python -B -I -S score.py verify
```

The standard-library scorer rebuilds the event counts, choices-to-branch join and missingness bounds. The [independent test](test_score297.py) uses the physical crossing and final ten individual predicate/contact samples, not cached endpoint scores. It cannot reconstruct images or independently recover nearest neighbors from hashes. Private checks compared original depth bytes, a second L1 implementation and the replayed simulator states. The [portable guide](portable.md) explains the external answer format and its limits. External answers do not inherit X or Y's training labels.
