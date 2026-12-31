# How much of Atlas is a new task, a new setting, or a new measurement?

[Registration](../2027-01-01-codex-408-atlas-cross-panel-census.md) · [Counts](card.json) · [Evaluator-only roster](panels.json.gz) · [Subset checker](../../../scripts/vla_diag_atlas_panel_census.py) · [Source reconstruction](census408.py) · [Independent SQL checks](audit408.py)

**The three released panels contain 2,252 requests, but only 378 distinct grounded instructions on six work surfaces.** Ignoring the order of the two pushes leaves 376 sets of directed relations. The 518 surface–inventory combinations are not 518 rooms. This is an inventory of three specific snapshots, not a pooled model test, new authorization or comparison of total task diversity.

| Source and evidence | Physical start designs | Surface × inventory | Grounded instructions | Requests |
|---|---:|---:|---:|---:|
| [262: clean placement, completed native measurements](../codex-262-atlas-placement-inventory/README.md) | 306 | 302 | 350 | 1,518 |
| [307: tabletop sorting, paired physical witnesses](../codex-307-atlas-sorting-kit/README.md) | 164 | 164 | 90 | 328 |
| [402: instruction reversals, paired physical witnesses](../codex-402-atlas-instruction-pairs/README.md) | 203 | 52 | 20 | 406 |
| **Union** | **673** | **518** | **378** | **2,252** |

**What does sorting add?** Of 90 two-bin assignments, 82 are already measured on at least one lower surface in 262. The tabletop set adds 328 new surface–goal combinations but only eight goals absent from the measured subset. These eight already existed as designs. Count 350 + (90 − 82) + 20, not 350 + 90 + 20. Only 18 goals in the union appear on all six surfaces; 48 occur on just one. The union contains 149 unordered inventories, 1,198 surface–goal combinations and 1,934 graph–goal combinations. A layout, seed or extra rollout cannot add a goal.

**What is actually being tested?** The 378 instructions comprise 30 single placements, 58 shared-receiver placements, 270 split placements, 16 single slides and four ordered double slides. Thus 358/378 are placements; more partner combinations alone will not establish broad skill diversity. Compare models using actual common requests. The 262 intersection for MolmoAct2 and TBD-VLA is 1,494 requests, not 2,252. A successful commissioning controller is not a model score. [404](../codex-404-rua-crossed-reference-parity/README.md) measures a small learned controller on 16 of the 402 requests. Different policies, control paths and partial receipts do not add tasks or count as a completed native panel here.

## How to count your subset

From the checkout root (Python 3.10+, standard library). The quick check reads only the frozen projection. Export to a new file. Use one JSON array of unique `request` strings from independently verified measurements; submit both directions for every selected 307 or 402 start. This checks identity and breadth, **not** execution provenance, training novelty or success. Do not expose the evaluator roster to a policy.

```sh
python -B -I -S scripts/vla_diag_atlas_panel_census.py --export atlas-rows.jsonl
python -B -I -S scripts/vla_diag_atlas_panel_census.py --subset ids.json
D=experiments/shared/codex-408-atlas-cross-panel-census
python -B -I -S "$D/audit408.py"
python -B -I -S "$D/test408.py"
python -B -I -S "$D/census408.py"
```

The last command reconstructs 262 from its frozen coverage reader, rebuilds 307 from screening and witnesses, and reconstructs the exact 402 archive from its four source readers. It does not replay physics. `audit408.py` uses SQLite to recount with named starts instead of physical specification plus seed. Card SHA-256 over canonical JSON without the final newline: `588f63be1c3e37fcfe0efa414671316b82ddccb725c405bb69dab5521615d7ab`.

The surface and sorted object names define the graph. A start binds the physical BDDL prefix and seed. `on` and `in` are different predicates. For placement the order in which the conjunction is written is immaterial. A slide distinguishes mover and reference, not the wording or the identity of an irrelevant object. For a double slide we preserve temporal order, but also report a second count that ignores it. No claim of statistical independence follows. The [stopped fixtures](../codex-156-atlas-actuated-quartets/README.md), [stove cycles](../codex-208-atlas-stove-roundtrip/README.md) and [signed slide pilot](../codex-213-atlas-slide-handoff/README.md) have separate evidence and are outside this snapshot.

**External denominators differ.** The [LIBERO paper](https://arxiv.org/abs/2306.03310) reports 130 tasks across its suites. [LIBERO-Plus, Appendix C.1–2](https://arxiv.org/html/2510.13626v3#A3) starts from 40 evaluation tasks, expands them into 14,000 candidates and retains 10,030 tests across seven perturbation dimensions. Neither unit equals the grounded instruction identities used here. We have not counted their scenarios under a shared equivalence rule and make no claim to surpass either benchmark on that basis.
