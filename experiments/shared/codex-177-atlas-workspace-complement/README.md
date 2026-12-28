# Can the same instruction transfer to a second workspace?

[Registration](../2026-12-28-codex-177-atlas-workspace-complement.md) · [Admission candidates](plan.json) · [New requests](execution.json) · [Card](card.json) · [Workspace scorer](../../../scripts/vla_diag_atlas_workspace_transfer.py)

**Same model, same requested objects, same sentence, different result.** In 120 matched single requests with the same layout number, TBD-VLA had 21 strict successes at the main table and two in the living room. Only two succeeded in both. In the kitchen versus study comparison, four of the 128 matched requests succeeded in both. These are paired counts, not independent samples or evidence of a background-only effect. Robot-relative geometry, workspace and physical state can change. A shared layout number is **not** a shared state.

## Recount the receipts or evaluate another model

From the root of a source checkout with Python 3.10+, NumPy and Pillow, use a new output directory. No weights, GPU or simulator are needed for the public recount.

```sh
python experiments/shared/codex-177-atlas-workspace-complement/card177.py --export workspace-example
python -m unittest discover -s experiments/shared/codex-177-atlas-workspace-complement
python scripts/vla_diag_atlas_workspace_transfer.py --first workspace-example/first-plan.json e201eda6ade8187a27f990dac1b5e65c1db16438be81b0c9623e4032cac7b5b2 workspace-example/first-results.json --second workspace-example/second-plan.json 42a70880de2d8f2ca6151210b198103131e6fe85ffbab28290deb836e329ce60 workspace-example/second-results.json --profile 3eaf19a0626654b8828d4c24053db78e64c9e639edb8b5259f2c5afe10c0d181
```

For your own policy, follow the [six-request contract](../codex-172-atlas-component-controls/README.md#score-your-own-policy) for each panel. Freeze two plans, one layout per graph, without repeating a graph across panels. Keep policy and adapter identities, reset seed and execution horizon fixed. Supply your own separately committed plan digests, response fingerprint and complete receipts. Never pass the evaluator's identity fields to the policy. `--first` and `--second` name input panels, **not** the comparison direction. The scorer groups by the full object set and assignment, checks the rendered instruction and predicates, and uses the physical order in `scores.<receiver>.order`.

- `same_layout` and `changed_layout` are separate. `first_only` and `second_only` refer to the named workspaces. `both` and `neither` refer to the named event. For `lost_by_end`, the event is a **loss**. Only pairs in which both sides have a defined follow-up enter `strict20`; likewise both sides must have had a strict window to compare loss. No opportunity gives `null`, not a zero.
- A missing registered result withholds the score (exit 2). A graph without a registered partner is counted as unmatched. Unknown or different response profiles are excluded, not rerun. These consistency checks neither reproduce the private physics traces nor authenticate submitted weights.

## What was measured

We took the 78 graph candidates remaining after the [first registration](../codex-121-atlas-dual-transfer/README.md), not another chance at rejected starts. All 78 passed the CPU checks on both assignments. Two main-table starts failed the original 86-pixel minimum (79 and 85 pixels); neither received any policy query. Of 76 admitted starts, 75 have a partner from the [first panel](../codex-172-atlas-component-controls/README.md). The other covers two semantic goals missing from that panel. No candidate was replaced.

Each start has four single requests and two simultaneous assignments. Of 456 slots, **32 single receipts already existed** with the same initial state and both RGB views. We preserved their response profiles, including 16 off the current reference. The other 424 were new physical trials. The first six are included in, not added to, that count. All nine sessions passed the same synthetic response check. All 424 trials passed independent CPU replay. Devices were checked at the boundaries of each trial; this does not certify exclusivity at every instant.

### New trajectories only

| Requests | Count | Stable grasp | Ever strict | Strict at end | Tolerant | First pass | Lost after strict | Strict 20 ticks later / followed | Other contact ≥3 consecutive ticks |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Single | 272 | 90 | 32 | 23 | 26 | 9 | 9/32 | 29/31 | 154 |
| Dual | 152 | 70 | 0 | 0 | 0 | 0 | — | — | 40 |

Among the 26 tolerant single successes, 23 were also strict; 16 involved extra closing and nine involved a regrasp. These last two sets overlap. A 20-tick follow-up is not the end of the episode. One first success occurred too late to follow for 20 ticks. Among 152 dual requests, 25 ended with exactly one requested placement locally sustained and released. None ended with both. This is not partial credit in SR.

**Do not infer an inability to combine two demonstrated skills.** In the 144 dual sentences with matching response profiles across the dual and both single controls, 121 had zero independent strict successes, 23 had one and **none had two**. The conditional joint score given two independent successes is undefined. The other eight dual sentences have off-profile controls.

| New trial scope | Physical ticks | Policy queries | Simulated s | Control wall s | Waiting s |
|---|---:|---:|---:|---:|---:|
| Single | 76,160 | 6,528 | 3,808 | 3,039.23 | 1,697.44 |
| Dual | 85,120 | 7,144 | 4,256 | 3,410.74 | 1,848.87 |

These are sums of per-episode intervals at 20 Hz lockstep with 12 actions per query and a truncated last chunk. Wall time includes the waits, not startup or replay. Parallel elapsed time is different. A negative wall-minus-simulator gap is compatible with substantial waiting; this is not a Pace measurement.

### Matched workspaces, including existing evidence

| Single requests, order A → B | Layout number | Eligible | Both strict | A only | B only | Neither | Tolerant A / B | First pass A / B |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Main → living | Same | 120 | 2 | 19 | 0 | 99 | 26 / 2 | 5 / 2 |
| Kitchen → study | Same | 128 | 4 | 15 | 2 | 107 | 22 / 6 | 10 / 3 |
| Main → living | Changed | 24 | 0 | 2 | 0 | 22 | 3 / 0 | 1 / 0 |
| Kitchen → study | Changed | 0 | — | — | — | — | — | — |

Of 360 possible single pairs, 60 were missing one side, 27 had off-profile evidence and one had an unknown response. This leaves 272 **pairs**, not the 272 **new episodes** above. Of 180 possible dual pairs, 30 lacked one side. Both sides failed all 150 matched dual requests. Do not pool different layout strata or infer a model ranking from one policy.

### Distinct clean native coverage

| Count, not success | Prior union | Updated union | Parser capacity |
|---|---:|---:|---:|
| Physical workspaces | 4 | 4 | 4 |
| Workspace–object graphs | 99 | 167 | 180 |
| Physical starts | 103 | 171 | 900 |
| Distinct goal predicate sets | 208 | 210 | 210 |
| Graph × assignment tasks | 574 | 998 | 1,080 |
| Graph × layout × assignment requests | 590 | 1,014 | 5,400 |

The 210 different goals are 30 single and 180 dual predicate sets. They still use a narrow placement vocabulary. The 1,014 TBD-VLA requests include 684 singles and 330 duals. Counting [MolmoAct2](../codex-174-atlas-molmo-components/README.md) on 534 of those requests and SmolVLA on 20 gives 1,568 **model–request records**, not 1,568 tasks. Only four requests are common to all three in this subset. These are Atlas counts, not the frozen Core table. Parser capacity includes unverified or inadmissible starts. None of these counts establishes training-set novelty or more distinct rooms than another benchmark.
