# Does a workspace change affect both policies the same way?

[Registration](../2026-12-28-codex-182-atlas-molmo-workspaces.md) · [Frozen roster](plan.json) · [Prior admission](../codex-177-atlas-workspace-complement/README.md) · [Evidence card](card.json) · [Recount](card182.py) · [External comparison](../../../scripts/vla_diag_atlas_workspace_overlap.py)

**On the same 128 kitchen–study requests, TBD-VLA went from 19 strict successes to six. MolmoAct2 went from 36 to 44. Yet MolmoAct2's first-pass successes fell from 23 to nine.** Thus even the direction of a change can depend on the policy and the criterion. This does not show that one room is inherently easier, nor that recovering a grasp caused the difference.

## Same requested objects, instruction and layout number

The two policies see matching initial states and cameras **within** a workspace. Between workspaces the geometry and observations can change. The first two numeric columns specify the sampling units: four single assignments on the same objects are not four independent object sets. This table uses both panels for both policies.

| Single requests A → B | Pairs | Object sets | Policy | Strict A → B | Both strict | A only | B only | Neither | Tolerant A → B | First pass A → B |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|
| Main → living | 120 | 30 | TBD-VLA | 21 → 2 | 2 | 19 | 0 | 99 | 26 → 2 | 5 → 2 |
| Main → living | 120 | 30 | MolmoAct2 | 30 → 20 | 12 | 18 | 8 | 82 | 30 → 21 | 20 → 0 |
| Kitchen → study | 128 | 32 | TBD-VLA | 19 → 6 | 4 | 15 | 2 | 107 | 22 → 6 | 10 → 3 |
| Kitchen → study | 128 | 32 | MolmoAct2 | 36 → 44 | 23 | 13 | 21 | 71 | 37 → 43 | 23 → 9 |

For instance, only 23 of MolmoAct2's 36 kitchen successes also succeeded in the study. It gained 21 but lost 13. Its first-pass results went in the opposite direction (two in both, 21 only in kitchen, seven only in study). These differences cannot be read off the net gain alone.

### Does the direction agree within object sets?

Count strict successes within each set of four assignments in both rooms. Each row gives the direction for TBD-VLA; columns give the direction for MolmoAct2. `Tie` includes two zeros, not just two successes. All groups that entered the intersection were complete here. The CLI also reports `complete_only` for future panels with partial groups.

| Workspaces A → B | TBD-VLA | Molmo: more in A | Molmo: tie | Molmo: more in B |
|---|---|---:|---:|---:|
| Main → living | More in A | 6 | 5 | 3 |
| | Tie | 5 | 7 | 4 |
| | More in B | 0 | 0 | 0 |
| Kitchen → study | More in A | 1 | 3 | 6 |
| | Tie | 6 | 8 | 7 |
| | More in B | 0 | 0 | 1 |

Both policies declined in aggregate from main to living, but only **6/30** object sets declined for both. In the kitchen–study comparison, **6/32** sets declined for TBD-VLA and improved for MolmoAct2. The objects recur across sets. These are descriptive counts, not independent votes or tests of statistical significance.

### Which opportunities are absent?

| Single pool | Candidate pairs | Missing room | Layout changed | Missing or different profile after layout check | Common |
|---|---:|---:|---:|---:|---:|
| Main → living | 180 | 20 | 28 | 12 | 120 |
| Kitchen → study | 180 | 40 | 4 | 8 | 128 |

For MolmoAct2 **alone**, no response profile was missing or off-reference. Its full same-layout samples have 132 main–living pairs (strict 30 → 21, both 12) and 136 kitchen–study pairs (38 → 48, both 25). Under changed layouts, the 28 main–living pairs had 6 → 0 strict (both zero), and the four kitchen–study pairs 2 → 1 (one in both). Never pool the changed-layout results into the common table. Exclusion order also matters when comparing this table to a single-policy report.

## New MolmoAct2 trajectories only

Using the [original worker](../codex-174-atlas-molmo-components/run174.py) with `--panel 182`, we reused the 76 starts already admitted in 177. The two starts previously refused were not retried. The [first six](pilot.json) count once. Eight further partitions contain [60](shard0.json.gz), [60](shard1.json.gz), [60](shard2.json.gz), [54](shard3.json.gz), [54](shard4.json.gz), [54](shard5.json.gz), [54](shard6.json.gz) and [54](shard7.json.gz) requests. All sessions passed the same synthetic output checks. Independent CPU replay agreed for **456/456**. Devices were checked at trial boundaries, not continuously.

| Scope | n | Stable grasp | Ever strict | Strict | Tolerant | First pass | Lost / ever | Strict20 / followed | Other contact ≥3 ticks |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Single | 304 | 166 | 73 | 69 | 66 | 30 | 4/73 | 72/72 | 140 |
| Dual | 152 | 131 | 0 | 0 | 0 | 0 | NA | NA | 58 |

**All four losses occurred after a successful 20-tick check.** One additional first success occurred too late to follow and still passed at the end. This is why the end-of-budget outcome and the follow-up are separate. The 66 tolerant successes were also strict. Three other strict successes failed the bystander limit. Strict tests the sustained terminal goal and absence of monitored finger contact in the last ten ticks. Tolerant allows retries but requires target release and minimal collateral effects over the episode. It is **not** a superset of strict. Of those 66, 36 involved extra closing and 16 involved a regrasp; the tags overlap. First pass requires both rules without a brush, exactly one close per requested target in total and one stable grip segment for each.

| Scope | Physical ticks | Policy calls | Simulated seconds | Control wall seconds | Waiting seconds |
|---|---:|---:|---:|---:|---:|
| Single | 85,120 | 8,512 | 4,256 | 7,412.47 | 5,912.42 |
| Dual | 85,120 | 8,512 | 4,256 | 7,481.27 | 5,909.02 |

Each single used 280 ticks and each dual 560 at 20 Hz. Waiting is part of controller wall time. Sums over parallel trajectories are not the elapsed time of the job. Setup and replay are outside the interval. This is **lockstep**, not continuously advancing Pace.

## Dual requests: zero global success can hide partial progress

On the **new** 152 dual requests, MolmoAct2 ended with one locally maintained, supported and released placement 56 times, neither 96 times and both zero times. Its two single controls yielded zero, one or two independent strict successes for 88, 59 and five requests. Of the five with both controls successful, only one retained a single placement under the combined instruction, and none completed it. Partial placement is not credit in SR.

For the direct comparison with 177, eight of the 152 dual requests had off-profile single controls for TBD-VLA. Of the remaining **144** sentences, both models scored zero strict. TBD-VLA retained one requested placement on 23 and MolmoAct2 on 54 (14 both, nine TBD only, 40 Molmo only, 81 neither). Check `scores.paired.scores.common` for the matched component counts. No sentence had successful independent controls for both models, so there is **no matched estimate** of which is better at combining two demonstrated abilities. Separately, the cross-workspace two-panel comparison above contains 66 main–living and 68 kitchen–study dual pairs on matching layouts. Both policies recorded zero strict on both sides throughout. Those are not additional trajectories.

## Recount the archived comparison or score two new policies

From the repository root, Python 3.10+, NumPy and Pillow. No weights, simulator or GPU for this step. Use a new output directory. Four input bundles are named by **policy and panel**, not by room.

```sh
D=experiments/shared/codex-182-atlas-molmo-workspaces
python -m unittest discover -s "$D"
python "$D/card182.py" --export overlap-example
X=overlap-example
L0=e201eda6ade8187a27f990dac1b5e65c1db16438be81b0c9623e4032cac7b5b2
L1=42a70880de2d8f2ca6151210b198103131e6fe85ffbab28290deb836e329ce60
R0=92dcf29312d6d6828a0e11a48ba97259ef35c170efdc1fbb639ed8beaf9a989e
R1=cbe7da25591bdacbe277cc078f6f452434f0b0f82f1445c82da52c9afba5539c
LP=3eaf19a0626654b8828d4c24053db78e64c9e639edb8b5259f2c5afe10c0d181
RP=3ce297e5fccde82b14ff6a3d508766228cca0900c890ac7a31d50c1cfdc79667
python scripts/vla_diag_atlas_workspace_overlap.py \
  --left "$X/left0-plan.json" "$L0" "$X/left0-results.json" \
  --left "$X/left1-plan.json" "$L1" "$X/left1-results.json" \
  --right "$X/right0-plan.json" "$R0" "$X/right0-results.json" \
  --right "$X/right1-plan.json" "$R1" "$X/right1-results.json" \
  --profiles "$LP" "$RP"
```

For new models, preregister two disjoint [six-request panels](../codex-172-atlas-component-controls/README.md#score-your-own-policy) per model. Use the same locations in corresponding panels. Independently supply the four trusted plan digests and two policy-specific response fingerprints; do not infer trusted values from a submission. Only the evaluator may see the task keys, physical labels, and response references. All measured assignments are required. Missing evidence withholds the result (exit 2), rather than counting as failure. Do not resubmit uncertain actions.

- `scores.overlap` in the archived card corresponds to the CLI above. The [single-policy comparison](../../../scripts/vla_diag_atlas_workspace_transfer.py) on `right0` and `right1` also reports matched requests outside the intersection, including changed layout numbers. The [component comparison](../../../scripts/vla_diag_atlas_paired_components.py) on `left1` and `right1` uses within-policy triples at one start, not workspace pairs.
- Validate **between policies** that each start has identical reset, handover and both starting camera hashes. Then pair **between workspaces** by all four objects including distractors, assignment, instruction and layout number. Compare each policy to **its own** reference in each workspace. A missing room, a changed layout number and an unknown or off-reference response are separate exclusions, in that order. A layout number does not guarantee the same robot-relative geometry or the same image across rooms. No layout 4 reflection occurs in these two panels.
- The public check binds compact evidence, not model identity or private traces. The original runs compared physical outcomes, command and state streams, and clocks in independent CPU replay. The lockstep cadence was ten actions per query for MolmoAct2 and twelve for TBD-VLA. Do not infer deployment throughput, training exposure, an architectural effect or a background-only intervention.

## Coverage, not a new task count

The [first MolmoAct2 panel](../codex-174-atlas-molmo-components/README.md) had 534 requests. Adding 456 gives **990** on 165 starts. These were already present for TBD-VLA. On this clean native inventory the [distinct union](../codex-177-atlas-workspace-complement/README.md#distinct-clean-native-coverage) stays at **1,014 distinct requests**, 998 graph–assignment tasks, 210 goal predicate sets, 171 starts, 167 workspace–object graphs and **four** workspaces. The combined count rises from 1,568 to 2,024 **model–request records**, not 2,024 tasks. These are separate from the frozen Core and do not establish greater room diversity than another benchmark.
