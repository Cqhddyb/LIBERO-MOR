# Does the first choice follow the requested package?

[Registration](../2026-12-27-codex-133-rua-pick-word-cross.md) · [Original online trials](../codex-131-rua-living-hybrid/README.md) · [Conditions](inputs.json) · [New replies](answers.json) · [Recount](card.json)

In the online panel the first decision repeats across the update and interruption
arms. Within a layout, changing the package also changed the original destination.
Here the evaluator asks **all four package × destination combinations** at the
same physical start. The agent has not seen an update or taken an action yet.
The correct skill is named by the instruction. This checks instruction following
in the presence of images, not visual grounding or physical success.

For each layout, keep the original images, replace the wrist image with gray,
replace the front image with gray, or replace both. Gray is 127 in all three
channels; size, order, gripper opening, prompt template and model stay fixed.
The five layouts produce 80 design cells but only **64 distinct model inputs**:
20 for each image-bearing mode and 4 for gray, because the opening also matches.
Ten inputs are repeated from the online ledger with four identical replies each.
Only the other 54 are newly queried. No skill or robot is executed.

## Recount

```sh
D=experiments/shared/codex-133-rua-pick-word-cross
python "$D/exam133.py"
python "$D/card133.py"
python -m unittest discover -s "$D"
```

With Python 3.10+, NumPy and Pillow, the recount validates the input index,
prior real choices, gates and new receipts. For an independent input check,
pass `--source` to `exam133.py` with the five regenerated public camera pairs
from [129](../codex-129-rua-living-skills/gate129.py). Pixel changes invalidate
these identities. No private state or physical verdict goes to the planner.

Use the [standalone scorer](../../../scripts/vla_diag_rua_pickup.py) after
validating your own inputs. `Pick` uses 0/1 for the two package or receiver
indices and `None` for invalid output. A quartet fixes images and gripper opening.
`score` collapses identical quartets and rejects inconsistent duplicates.
`compare` checks a matched image intervention and reports how many ablated
inputs are shared. The same four gray controls are referenced by both splits;
they are not independent repetitions. Do not infer population-level differences
from four transfer layouts, or transfer the original model's identity to another.

## Transfer result

| Visible channels at pickup | Correct / distinct questions | Both names correct at fixed destination | All four correct | Changes when only destination changes |
|---|---:|---:|---:|---:|
| Both | 11/16 | 3/8 | 1/4 | 1/8 |
| Front only | 10/16 | 2/8 | 0/4 | 2/8 |
| Wrist only | 16/16 | 8/8 | 4/4 | 0/8 |
| Two gray images (shared) | 4/4 | 2/2 | 1/1 | 0/2 |

With both images, the agent answered `CHEESE` on both sides of five of the eight
fixed-destination contrasts. Replacing only the front image corrected five
answers and broke none. Replacing only the wrist image corrected none and broke
one. Two gray images sufficed on all four distinct instructions. This shows a
sensitivity of the **selection output** to the front input in this panel. It
does not show that the wrist image is necessary, that the agent grounded the
label visually, or that removing a camera improves physical task performance.
