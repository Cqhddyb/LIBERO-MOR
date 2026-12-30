# Does a policy still succeed when its target is paired with another object?

[Registration](../2026-12-30-codex-298-atlas-partner-triangle.md) · [Input graph](plan.json) · [Counts](card.json) · [Recount](audit298.py) · [Grade your own controls](../../../scripts/vla_diag_atlas_partner_triangle.py)

**The two policies finish 27 of the same individual requests, but have no fully successful two-way edge in common.** Their overlap is larger earlier in the process: they both achieve a stable grasp on the requested object in both directions of 27 edges. These are different denominators. A grasp at some point is not evidence that the first grasp was correct. The archived single-object recorder tracked stable holds of the target, not the identity of the first object gripped. That field stays `null`.

## Three questions on the same requests

* **Reverse the instruction.** Keep the reset, two initial images and receiver fixed. On the same AB scene, ask for A and then for B, as separate episodes. Both must pass. This defines one two-way edge. One start has two receivers, hence two edges and four requests.
* **Replace the partner.** Ask for A on AB and AC with the same destination, workspace and layout template. Count each unordered pair once. The two physical resets and views differ. The same design slot does not guarantee the same measured pose. This is an association, not an isolated image edit.
* **Remove the common object.** If AB and AC work both ways, does BC work both ways too? A triangle passes only if all six requests pass. Exactly two passing edges show where success does not extend to the third pair. This can happen for many reasons, including a manipulation failure. It does **not** demonstrate use of an elimination strategy. Only the [controlled calibration](../codex-297-rua-target-exclusion/README.md) knows which objects were supervised.

## Where success disappears

| Criterion | TBD-VLA single / 612 | MolmoAct2 single / 612 | Two-way edges / 306 (TBD, Molmo) | All six / 510 (TBD, Molmo) |
|---|---:|---:|---:|---:|
| Stable target grasp at least once | 204 | 350 | 43, 90 | 12, 39 |
| Reached strict at some time | 83 | 158 | 7, 14 | 0, 0 |
| Strict at the end | 58 | 146 | 2, 11 | 0, 0 |
| Tolerant with limited collateral | 68 | 144 | 3, 11 | 0, 0 |
| First pass | 25 | 58 | 1, 4 | 0, 0 |

Both policies held the target at some point on all their strict successes. **25/83** and **12/158** of the requests that reached strict no longer met it at the end. The original [definitions](../../../scripts/vla_diag_atlas_components.py) apply: strict requires the goal and no final-window finger contacts; tolerant requires release of the target and limited bystander effects throughout. Tolerant can therefore be *lower* than strict. First pass additionally limits grasp and close segments and excludes even a brush.

At the grasp stage, exactly two edges passed on 47 and 105 triangles, respectively. At terminal strict this happened on only **0 and 4**. Neither policy passed all six even at the earlier strict window. Treat the terminal six-way outcome as a floor check, not a useful standalone rank. On the easier test of four requests on one picture (two targets × two receivers), grasps passed on 15 and 34 starts, strict on 0 and 3 of 153.

| Same request, new partner | Unordered pairs | Both grasp (TBD, Molmo) | Both strict | Exactly one strict |
|---|---:|---:|---:|---:|
| Same design slot | 1,336 | 456, 776 | 86, 229 | 143, 249 |
| Changed design slot | 552 | 68, 175 | 6, 48 | 78, 143 |

These pairs share observations; object mix and available partners differ across rows. They are not independent votes or matched estimates of the effect of moving the object. The 510 overlapping triangles reuse 294 distinct edges (588 requests, 147 starts) 1,530 times, up to eight times per edge. The edge and replacement tables keep the other 12 edges too. Across all levels, 16 and 24 distinct object pairs pass the two-way grasp test. Any fixed list touching every such pair would need at least 4 and 6 names respectively (minimum vertex cover); at strict this falls to 1 and 2. This constrains a **hypothetical fixed-anchor rule**, not a model's vocabulary, supervision, architecture or understanding.

## Rebuild from the repository

The [four-workspace run](../codex-182-atlas-molmo-workspaces/README.md) supplies 165 common starts. Eleven different and one missing response profiles remove 12 entire quartets, based only on the plans, leaving 153 starts with 30 grounded meanings. No new trials. [A second reader](recount298.py) binds all results to the earlier [parent digest](../codex-250-rua-target-transfer/plan.json), reads the endpoint columns, builds neighborhoods from object names and verifies coverage by maximum independent sets. Requires Python 3.10+, NumPy and Pillow. Choose a new export directory.

```sh
D=experiments/shared/codex-298-atlas-partner-triangle
python -B experiments/shared/codex-182-atlas-molmo-workspaces/card182.py --export four-controls
python -B -I "$D/plan298.py" four-controls
python -B -I "$D/audit298.py" four-controls
python -B -I "$D/test_triangle298.py"
```

## One model of your own

Use one or more [component plans and full receipts](../codex-172-atlas-component-controls/README.md) with one policy identity, horizon, independently fixed response profile and disjoint starts. Freeze the output `seal` **before** evaluation. Supply one result file per plan in order. The scorer requires all six controls and scores only the four singles. It does not authenticate weights or rerun physics. A stand-alone graph is not the intersection across policies. To reproduce the left side above from the export:

```sh
score() {
  python -B -I scripts/vla_diag_atlas_partner_triangle.py "$@" \
    --profile 3eaf19a0626654b8828d4c24053db78e64c9e639edb8b5259f2c5afe10c0d181 \
    --part four-controls/left0-plan.json e201eda6ade8187a27f990dac1b5e65c1db16438be81b0c9623e4032cac7b5b2 \
    --part four-controls/left1-plan.json 42a70880de2d8f2ca6151210b198103131e6fe85ffbab28290deb836e329ce60
}
score plan
score grade --seal 7f4fb860b57ec76b9a72b95d44f131c80ef86265c6848e4f0432689fc79dbee3 \
  --results four-controls/left0-results.json --results four-controls/left1-results.json
```

Histograms are indexed by the number of passing directions (0–2), passed two-way edges (0–3) or passed requests after changing partners (0–2). `by_level` follows the frozen `levels` array. `common` intersects the same requests before counting, not the two totals. An empty histogram has no opportunities, not zero percent accuracy.
