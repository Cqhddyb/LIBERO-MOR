# How many Atlas placements have actually been measured?

[Registration](../2026-12-29-codex-262-atlas-placement-inventory.md) · [Frozen counts](card.json) · [Rebuild](inventory262.py) · [Independent check](audit262.py) · [New policy entry](../codex-257-atlas-policy-entry/README.md)

**1,518 clean requests, but only 350 distinct placement goals.** They use six work surfaces. The 302 object graphs are not 302 rooms. Only 244 of the 350 goals have been tested on more than one surface, and just six on all six. These are observations, not successes. Intersect the request IDs *before* comparing models.

## Recount or check a subset

Run in the repository root. Python 3.10+; no model, simulator, network or GPU. Choose a fresh output path. The export is evaluator-only. Do not give it to a policy or use the presence or absence of rows to issue runs.

```sh
D=experiments/shared/codex-262-atlas-placement-inventory
python -B -I -S "$D/inventory262.py" --out atlas-counts
python -B -I -S "$D/audit262.py" atlas-counts
python -B -I -S "$D/test_inventory262.py"
# Optional: rebuild the older single-goal evidence from the upstream receipt readers (NumPy and Pillow).
python -B -I "$D/audit262.py" atlas-counts --sources
```

`requests.json` contains **both measured and unmeasured** designs from the specified sources. `frames` lists membership, not success or eligibility. `joint` means that a privileged controller witnessed the design, not necessarily at the native policy's actual reset. `camera_excluded` is specific to the joint panel. `complete` maps each model to the coverage source of its closed panel. `partial` records verified receipts within an unfinished panel, never a score. A reused request may have multiple historical sources; the export assigns it once. Full identity digests bind the policy, adapter and reset seed, not just a model name.

To measure the breadth of your own independently verified subset of the **1,518**, put the matching `request_id` strings in one JSON array and run `python -B -I -S "$D/inventory262.py" --subset ids.json`. It refuses unmeasured IDs, repeats and an empty list. It counts coverage, **not** the authenticity of your receipts. For example, filtering `requests.json` to the 20 entries with `smol` in `complete` gives one graph, five start designs and four meanings. Use the [native host contract](../codex-236-atlas-native-start-kit/README.md#host-integration) to verify an actual execution.

## What changed from the four-workspace count?

| Clean placements, snapshot `7b5cf7b` | Workspaces | Graphs | Start designs | Graph × assignment | Meanings | Requests |
|---|---:|---:|---:|---:|---:|---:|
| [Original parser bank](../codex-031-atlas/README.md), candidates only | 4 | 180 | 900 | 1,080 | 210 | 5,400 |
| [Joint controller catalog](../codex-231-atlas-joint-catalog/README.md), including excluded requests | 6 | 303 | 303 | 680 | 320 | 680 |
| Native single-object | 6 | 207 | 211 | 828 | 30 | 844 |
| Native two-object, [split and shared](../codex-244-atlas-joint-breadth/README.md) | 6 | 247 | 247 | 484 | 238 | 484 |
| Native two-object, [complement](../codex-245-atlas-native-complement/README.md) | 2 | 95 | 95 | 190 | 164 | 190 |
| Native two-object union | 6 | 300 | 300 | 674 | 320 | 674 |
| **Native single and two-object union** | **6** | **302** | **306** | **1,502** | **350** | **1,518** |

* The [1,014 earlier requests](../codex-182-atlas-molmo-workspaces/README.md#coverage-not-a-new-task-count) are still the measured subset of the original bank, **not** the full extension. The [low-table and floor panel](../codex-191-atlas-low-second-policy/README.md#time-and-distinct-inventory) added 240 requests but no new meanings. The 410 split requests in 244 were already included in that 1,254. Only 74 shared-receiver requests and the separate 190-request complement are additional.
* Of the 164 meanings in the complement, **82 already occurred in 244**. The six camera exclusions still remove six requests at three starts. Those meanings are measured elsewhere, so the count of different conjunctions stays at 320. The excluded starts are not validated by those other observations. For 330 original requests use the [native-reset controls](../codex-234-atlas-native-reset-witness/README.md), not the earlier mismatched witness states.
* Graphs combine work surface and object inventory. Start designs bind physical specification and seed; they do not guarantee identical measured inputs across models or controllers. Meanings use sorted grounded predicate sets. `ap-br` can entail different concrete receivers. Rewording, changing layout or measuring another model does not add a goal. The table does not sum success rates, assert independent samples, establish training novelty, or rank task diversity against other benchmarks. The placement vocabulary is narrow; 350 predicate sets are not 350 distinct skills.

## Which measurements overlap?

| Closed panels only | Model–request records | Meanings |
|---|---:|---:|
| TBD-VLA | 1,518 | 350 |
| MolmoAct2 | 1,494 | 350 |
| SmolVLA (historical single-object panel) | 20 | 4 |
| **Total observations, not unique tasks** | **3,032** | **350** |

TBD-VLA and MolmoAct2 have **1,494 requests in common**, versus four common to all three completed panels. The [separate SmolVLA continuation](../codex-258-atlas-smolvla-matched/README.md) contributes 112 verified receipts on 56 starts, 104 meanings, with 298 of the 410 still missing from this snapshot. Counting those receipts yields 3,144 observations and a three-way intersection of 116, **not** a completed three-policy comparison. It adds zero requests to the union. The pilot is included once. The snapshot reads only the original pilot and groups 0–4 even if later groups exist. No trial was added by this recount.
