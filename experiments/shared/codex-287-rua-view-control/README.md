# Separating camera sensitivity from correct use of a view

[Registration and execution](../2026-12-30-codex-287-rua-view-control.md) · [Counts](card.json) · [Development](dev.json.gz) · [Transfer](transfer.json.gz) · [Scoring API](../../../scripts/vla_diag_rua_view_control.py)

**Removing the front image changes many more decisions, but that does not imply reliable spatial routing.** With the forward menu, blanking the front changed 539 of 1,062 decisions with valid tools on both sides. Blanking the wrist changed 92 of 1,076. With reversed aliases these counts were 332/1,098 and 46/1,128. The model selected the correct split tool on both layouts for at most 6 of 292 instructions in **any** condition. These are observed responses to two specific interventions, not a causal diagnosis of training or architecture.

| Menu | Real input | Correct / 1,168 | Split, both / 292 | Same bin, both / 292 | Invalid references | Gains / losses vs both |
|---|---|---:|---:|---:|---:|---:|
| Forward | Both | 389 | 6 | 36 | 59 | — |
| Forward | Front only | 470 | 1 | 82 | 39 | 114 / 33 |
| Forward | Wrist only | 538 | 1 | 126 | 47 | 262 / 113 |
| Forward | Neither | 805 | 0 | 259 | 34 | 543 / 127 |
| Reversed | Both | 585 | 1 | 146 | 16 | — |
| Reversed | Front only | 568 | 5 | 145 | 24 | 15 / 32 |
| Reversed | Wrist only | 529 | 6 | 121 | 55 | 46 / 102 |
| Reversed | Neither | 520 | 0 | 158 | 58 | 24 / 89 |

The paired changes tell a different story from a comparison of marginal scores. With the forward menu, either omission lost **all six** split pairs that had been correct with both images and gained one different pair. With the reversed menu, the one correct dual-image pair was lost in both ablations. Five or six other pairs became correct. No start passed all eight assignments. The forward gain of 149 correct choices with only the wrist includes **17 fewer** individually correct split decisions (291 to 274); it comes from the same-bin cases. The effect changes sign under the other menu. Do not conclude that worse images help the agent.

## Protocol

Use [283](../codex-283-rua-visual-tool-binding/README.md) as the pre-existing baseline. Both original image positions and all text, including the front-view reference for left/right, remain present. The missing camera is an RGB constant of 127 in the same slot. Losing the front also removes the reference frame for the instruction. Neither view is replaced by an alternative sensor. The camera host verifies **both** original images before substitution, checks the result again, and sends no mask labels or state. The two original conditions were **not run again**. The frozen 2B peer made 128 new development and 4,672 new transfer calls. Both new conditions had the same input-token digest as their fully observed counterparts. No alias or view was selected after scoring.

A–D are scored by the last-position logits, not free generation. The 165 tied maxima in new transfer calls remain INVALID. Accuracy, gains and losses use every reference, including invalid decisions. The valid-tool change fractions above exclude pairs with an invalid decision on either side. Repeated blank views count as references but were deduplicated for inference. The 146 transfer starts use four existing surfaces and 42 object combinations outside development, not necessarily unseen in training. No robot action, simulator step, physical success, live deadline or policy intervention is measured here.

## Verify

From the repository root, Python 3.10+; the first two commands need only the standard library. The third also checks synthetic materialization if NumPy is installed.

```sh
D=experiments/shared/codex-287-rua-view-control
python -B -I -S "$D/exam287.py"
python -B -I -S "$D/recount287.py"
python -B -I -m unittest discover -s "$D"
```

The second command reconstructs all four inputs, resolves ties and counts gains, losses and paired selections from the raw logits. Expected card digest: `11e171b636238b8bb7b635711c88d9b459a2d60e337325c207986b12270ebe45`. In the API `front` and `wrist` name the **retained** view. `both` and `neither` are the earlier two conditions. The original and reduced-input controls are all needed; missing records must not become guesses or zeros.
