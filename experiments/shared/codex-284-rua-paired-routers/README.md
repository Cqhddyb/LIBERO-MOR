# Do better tool choices carry over to a different layout and menu?

[Registration](../2026-12-30-codex-284-rua-paired-routers.md) · [Selection and paired counts](card.json) · [Physical outcomes and camera control](panel.json) · [Portable reader / 中文速查](portable.md)

**The 8B supervisor selected the correct tool on 862/1,168 requests with the forward menu. Of the 473 additional correct choices over 2B, 460 came from cases where both objects go to the same bin.** Only 13 came from requests that require splitting the objects across two bins. An improvement in total accuracy can therefore coexist with poor use of the spatial information needed for a split.

## Same text, both layouts, both menus

The 146 transfer starts span four familiar work surfaces and 42 object combinations outside the four development starts. Each has four instructions and two physical layouts. For each of the 292 split intentions the correct left/right assignment must reverse when the objects exchange places. For the 292 same-bin intentions it must stay the same. Forward and reversed interchange the mapping between letters and tools, with the menu text updated accordingly. No prompt or condition selection.

| Supervisor / real views | Correct / 1,168 | Same bin, both / 292 | Split, original / 292 | Split, exchanged / 292 | Split, both / 292 | Strict / 1,168 | Split strict, both / 292 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2B forward | 389 | 36 | 169 | 122 | 6 | 376 | 5 |
| 8B forward | 862 | 273 | 227 | 77 | 24 | 844 | 24 |
| 2B reversed | 585 | 146 | 292 | 1 | 1 | 581 | 1 |
| 8B reversed | 716 | 192 | 284 | 16 | 9 | 706 | 9 |

* The 8B supervisor passed 24 split pairs under one mapping and nine under the other. **No split pair passed under both mappings** for either supervisor (0/292 each). Under that same joint rule 8B retained 192/292 same-bin pairs and 2B retained zero. The two checkpoints also solved disjoint sets of split pairs within each menu. The comparison is at the level of the same intention, not a difference of totals.
* With both images replaced by gray, 8B made **876/1,168 (75%)** correct selections under either menu and passed all 292 same-bin pairs, but **no split pair**. Each fixed split choice can be right on only one of the two layouts. The gray control is not a recommendation to discard visual inputs. The separate [single-view interventions](../codex-287-rua-view-control/README.md) concern 2B only.
* **Why keep the action check?** With the same [measured four-tool bank](../codex-285-rua-physical-tools/README.md), the intended tool could satisfy both layouts on 280/292 split requests. Of 324 forward 8B failures, 282 different valid choices and 17 invalid selections would have succeeded with the correct tool from the original initial state. For the remaining 25 no measured tool met the user's goal; 18 of these were already correct selections. This is an offline counterfactual, not a retry after a failure. It does not prove the task impossible.
* The [separate camera fault injection](../codex-286-rua-frame-archive/README.md) also matters for 8B: under reversed aliases, serving the exchanged frame first and reusing it for the original sent **584 wrong pairs** but increased the number correct from 716 to 717 (22 gains, 21 losses). Both-layout split success fell from nine to zero. Original scores use verified images, not this fault.

## Scope and reproducibility

A non-blind follow-up to [283](../codex-283-rua-visual-tool-binding/README.md). Frozen Qwen3-VL-2B-Instruct and Qwen3-VL-8B-Instruct, identical text, ordered RGB bytes, packet and token digests on every call. The checkpoints and inference runtime are pinned. Only the 8B checkpoint was queried here: 72 distinct development inputs and 2,672 distinct transfer inputs (2,336 real, 336 constant-image), excluding synthetic checks. Blank inputs are reused across layouts and work surfaces. All 32 ties at the highest transfer score are INVALID, not dropped or retried. For unique 8B transfer calls, processing and forward p50/p95 were 76.36/78.61 ms; host wait 84.42/87.00 ms **includes** that interval. This is not a wall-clock deployment rate.

Counts concern two stateless supervisors with a constrained four-way readout and one privileged geometric controller. Multiple references to the same input, start or trajectory are not independent trials. The physical comparison reuses existing measured branches, not an online feedback loop. Original layouts were preselected by physical witnesses. These results do not identify a training or architectural cause, separate letter from ordering effects, establish training novelty or add native VLA entries.

From the repository root, Python 3.10+ and the standard library:

```sh
D=experiments/shared/codex-284-rua-paired-routers
python -B -I -S "$D/verify284.py"
python -B -I -S "$D/bundle284.py" RUA-Paired-Supervisors-284.zip
```

[Archive](archive.json): 82 files, 4,099,033 bytes, SHA-256 `e451e9bfb61d3bac899b6c16b66198d35eaff55f85eacf7c34ef1b54ab91742a`. Run `python -B -I -S verify.py` after extraction. Contains the external worker adapter and physical grader. No original pixels, action tapes, credentials or model weights. New participants need their own authorized image source or already sealed answer files.
