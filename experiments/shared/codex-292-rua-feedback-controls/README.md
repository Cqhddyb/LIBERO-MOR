# Can the supervisor use all four replies?

[Registration](../2026-12-30-codex-292-rua-feedback-controls.md) · [Confusion matrices](card.json) · [Run your own / 中文](portable.md) · [Physical feedback panel](../codex-290-rua-feedback-guard/README.md)

**A was not hardwired by the interface.** On the original feedback panel 2B chose A on every unique transfer question. Yet when directly asked for a letter on new artificial inputs, the same checkpoint also returned D. It did not return B or C on those 64 requests, and never returned C across all three synthetic levels. On the explicit action cues the 8B worker used all four replies and matched 60/64 operations. Neither worker has perfect direct-letter compliance. Keep the original scores and label their dependence on this exact readout.

| Synthetic check | 2B / 64 | 2B all four / 16 | 8B / 64 | 8B all four / 16 |
|---|---:|---:|---:|---:|
| Directly specify the response letter | 24 | 0 | 48 | 8 |
| Specify an operation, map it to a menu entry | 28 | 0 | 60 | 12 |
| Give the first object's state in words, choose an operation | 20 | 0 | 49 | 9 |
| Constant A, external test fixture at any one level | 16 | 0 | 16 | 0 |

Use the 2B and 8B columns for the two frozen checkpoints; the last row is the same artificial worker baseline for both, **not** another model. At each level the 16 groups cross two synthetic object pairs, two target assignments and four operations. Rotate the forward and reversed menus by two places for four total mappings. Each action maps to A, B, C and D once per group. The direct-letter quartet therefore requests four different letters. Both images are constant gray. The input states are written by the evaluator and are not robot feedback.

**Interpretation.** A scripted check that asks only for A tests the wire, not response coverage. The action-cue result argues against a universal inability of the 8B interface to select the other letters. It does not establish that the supervisor can recognize a misdelivery in a physical scene: even in the text-state condition the 8B worker reported the wrong bin correctly on only 8/16 intended wrong-bin calls. Nor can the difference from the recorded-image panel isolate a vision or training cause. Prompt wording, contents and uncertainty differ. These post-hoc controls do not admit, exclude or rerank participants.

Both original workers used the same 192 distinct prompts, gray bytes and input token sequences. Readout is a constrained next-token decision over A–D, with exact ties counted as invalid (2B: 4, 8B: 1). A separate parser extracts the desired letter from each actual text and scores the raw four values. From the repository root run `python -B -I -S experiments/shared/codex-292-rua-feedback-controls/exam292.py verify` or build the [portable kit](archive.json) with `bundle292.py OUTPUT.zip`. No physical measurements or private data are needed for these checks.
