# Would a dispatcher that never sees a picture get 75%?

[Registration](../2026-12-30-codex-282-rua-square-swap.md) · [Spatial key and reusable scorer](../../../scripts/vla_diag_rua_square_swap.py) · [Results](card.json) · [Original moments](original.json.gz) · [First 16](pilot.json.gz) · [Remaining 588](rest.json.gz)

**Yes, on this balanced four-tool interface.** A controller treating the
first-mentioned object as the left one always selects the right routing tool
on the original layouts. Exchange the physical positions while keeping the
words fixed, and this controller fails every split assignment. Shared-bin
instructions do not require resolving left versus right. The result is
900/1,200 correct selections even though **zero of 300 split instructions**
work on both layouts. This is a deterministic control, not a learned policy.

| Selection rule | Total correct | Both layouts, split | Both layouts, same bin | All eight at a start |
|---|---:|---:|---:|---:|
| First mentioned means left | 900/1,200 | 0/300 | 300/300 | 0/150 |
| Evaluator spatial key | 1,200/1,200 | 300/300 | 300/300 | 150/150 |

For each split sentence the correct tools are opposites. Any deterministic
function of the sentence and constant menu can select at most one correctly.
The second row uses hidden labels; it is a wiring check, not an agent. A
randomized dispatcher could get a pair right by chance. Measure behavior
on fixed inputs and report the two kinds of intent separately.

## Which images changed?

The [original 151 starts](../codex-281-atlas-square-cameras/README.md) were
read back, never re-rendered. All placed the first-mentioned object to the
left, with horizontal centroid gaps of 43.2–62.9 pixels. We exchanged only
the two sampling ranges, keeping the same seed, objects, words, cameras,
receivers and bystander. Each of the 604 new requests was independently
reset, not flipped or relabeled. Four goals always shared the same physical
record. Only the 600 physically eligible requests were rendered; they passed
both reads and the 86-pixel front-area gate. The first-mentioned object was
now on the right, with gaps of 44.7–62.0 pixels (minimum required 16).

| Work surface | Original starts | Swapped physics passed | Visually paired | Paired intents |
|---|---:|---:|---:|---:|
| Main | 41 | 41 | 41 | 164 |
| Kitchen | 41 | 41 | 41 | 164 |
| Living | 32 | 31 | 31 | 124 |
| Study | 37 | 37 | 37 | 148 |

The living-room milk/popcorn pair (slot 85) had robot contact with the milk
carton during preparation and 129.2 mm drift. Six overlapping exclusion flags
are **one** rejected start. Do not score the model on this failure or remove
it from the original 151-start audit. There are 600 paired intents across
172 distinct grounded goals. This is not a new-room or zero-shot result.
The swapped layouts have no new demonstrations or physical tool outcomes.

## Recount from the repository root

Python 3.10+, no simulator or GPU. The independent reader rebuilds the
exchanged task identities, checks both physical and camera receipt sets,
then calculates sides with exact rational centroids from the measured sums.
Raw frames and segmentation maps are not included.

```sh
D=experiments/shared/codex-282-rua-square-swap
python -B -I -S "$D/audit282.py"
python -B -I -S -m unittest discover -s "$D" -p test_recount282.py
```

The complete tests also use the simulator host's Python dependencies (no
rollout). Use `python -B -I -m unittest discover -s "$D"`. Never expose the
reference order, moments, request IDs or goal suffixes to the participant.
