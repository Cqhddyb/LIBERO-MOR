# Can the same request survive both an instruction update and a blocked release?

[Protocol](../2026-12-29-codex-266-rua-update-release-coverage.md) · [Portable counter](../../../scripts/vla_diag_rua_joint_coverage.py) · [Development](development.json) · [Transfer](transfer.json) · [Independent check](independent266.py)

**In the kitchen/study panel, the agent succeeded in 45/64 episodes, but only 4/16 original requests succeeded in all four conditions.** For nine requests it passed three conditions and failed just one: the goal stayed the same and the gripper was prevented from opening. The living-room panel has the same pattern on three of eight requests. A release intervention with an unchanged instruction is worth testing separately, not just in combination with a new goal.

## What counts as coverage?

At a fixed physical start, ask for the same object and initial destination four times. Keep the destination or change it at tick 140. In each case, either leave the release alone or suppress opening on ticks 221–240. At tick 240 the bounded Qwen3-VL-8B-Instruct supervisor could retry release in direct control or delegate withdrawal. At 280 ticks the evaluator judges the **updated user request**, not the selected route or the agent's declaration. The same 20 Hz lockstep budget applies to every cell. This is a retrospective regrouping of [131](../codex-131-rua-living-hybrid/README.md) and [176](../codex-176-rua-tray-hybrid/README.md): **no new episodes or calls**. The two panels have different lower-level tools. Do not pool them.

| Transfer | Strict episodes | At least one of four | All four | Both objects pass all four | Both destinations respond appropriately to release / eligible |
|---|---:|---:|---:|---:|---:|
| Living room | 15/32 | 5/8 | 1/8 | 0/4 starts | 1/5 |
| Kitchen and study | 45/64 | 14/16 | 4/16 | 0/8 starts | 4/14 |

Each request family has four cells; the two objects share a start. `Both objects` thus requires eight passes at one layout, not eight independent tasks. This is a more demanding *different unit*, not a decline in per-episode SR. There is one realization per cell, not an estimate of reliability across random repeats.

| Strict pattern: keep-normal, keep-blocked, switch-normal, switch-blocked | Living room | Kitchen and study |
|---|---:|---:|
| `0000` | 3 | 2 |
| `1010` | 1 | 1 |
| `1011` | 3 | 9 |
| `1111` | 1 | 4 |
| Other patterns | 0 | 0 |

All recorded strict and low-impact tolerant patterns coincide here. They have [different physical definitions](../codex-263-rua-judge-conformance/README.md). The four column counts are 5/1/5/4 and 14/4/14/13. With `N` requests and just the marginals `c[i]`, the number passing all four lies between `max(0, sum(c) - 3*N)` and `min(c)`: **0–1** and **0–4**, respectively. The observed intersections are at the upper bounds. In these data the weakest condition limits full coverage; the failures do not primarily rotate between different requests in every column. This describes the observed combinations, not a causal benefit of changing the goal. A change of destination also changes the physical path and subsequent observations.

**Separate decision opportunities.** All four pickup prefixes matched at 140. Within each destination, the normal and interrupted prefixes matched through 220. Of the 16 and 32 release pairs, six and four respectively had incorrect prior routing. They remain in the coverage table. An eligible pair additionally needs an actual 20-tick block, clear normal release and bilateral contact on the requested object in the blocked arm. The last column requires eligible pairs at *both* destinations, with `RETRACT` on normal and `RETRY` on blocked at both. It is a behavioral check, not the strict predicate. A prefix mismatch withholds this conditional comparison, not the unconditioned physical results.

**Do not use a completion message as a judge.** In the living room one of five `DONE` reports was false, and 11/15 physical successes were called `FAILED`. In kitchen/study the counts were 0/10 and 35/45. Two families per panel reported all four verdicts correctly, including correct negatives. Neither panel had a family that both physically passed all four and reported all four as `DONE`. No unmatched transfer or development example has been added. Development alone: 6/8 and 14/16 strict, with 0/2 and 2/4 families passing all four.

## Portable host kit / 中文接入

Build the self-contained [offline kit](portable.md) with Python 3.10+; it includes four worked examples, a plan and receipt generator and the standalone scorer. No NumPy, credentials, network or simulator required. The package does not execute motions.

```sh
python -B -I -S experiments/shared/codex-266-rua-update-release-coverage/bundle266.py RUA-Joint-Coverage-266.zip
# Verify the ZIP, then run from a fresh extraction directory:
python -B -I -S joint.py verify
python -B -I -S joint.py prepare example.json demo
```

16 files, 176,198 bytes; SHA-256 `ba8487c5e7d4a66ac9e21a251146bc97666ef0c7509e01bf6aa86d6e77830680`. Python 3.10 and 3.14 produced identical archives. Replace the synthetic specification in a separate file to register your own trials. The blank template has **no result**, not eight failures. See [instructions in Chinese and English](portable.md) for `commit` and `grade`.

## Recount or evaluate your own verified host

From the root, Python 3.10+ standard library. Use a new export directory:

```sh
D=experiments/shared/codex-266-rua-update-release-coverage
python -B -I -S "$D/independent266.py"
python -B -I -S "$D/card266.py" --out joint-example
V=scripts/vla_diag_rua_joint_coverage.py
python -B -I -S "$V" joint-example/tray-transfer-plan.json \
  --pin df241112abf05ce2e47a0317c246dff2445b0678b6b2936afbdcf885d6d98860 \
  --records joint-example/tray-transfer-records.json \
  --ledger 233bd5d71a64a252f2fea71e4ef385870cfdc88842f96676d38de432cc65ae38
python -B -I -S -m unittest discover -s "$D"
# Optional original source readers and full checks need NumPy and Pillow.
python -B -I "$D/card266.py" --parents
python -B scripts/vla_diag_rua_audit.py --fairness
```

For another host copy the counter **and** [physical judge](../../../scripts/vla_diag_rua_endpoint_check.py) together. The exported files are worked examples. Do not expose evaluator data to a model.

1. Prepare a new plan with the same version and horizon, a policy/configuration digest and unique start digests. Each start has requests for objects `a` and `b`, in order. The second letter of each `initial` is receiver `p` or `r`. Register four distinct trial IDs per request in the column order above. Run the counter with just the plan and retain its pin **before** data collection.
2. Use `roster(plan)` to bind trial IDs to the initial and final goals and assigned intervention. Log the actual user and control events independently. Record the 140-tick executed action/state and pre-update observations as `prefix140`; `prefix220` adds the updated observation, decision and pre-fault action/state history. Hash comparable content only, excluding IDs, future text and timers. Preserve the full replay commitment and the independently measured `end` fields consumed by `physical()`. Use `changed` for the actual affected tick numbers, `mask` for target finger contact bits at 240 and `held` for any bilateral grasp. Supply the selected route or null, and the actual recovery and terminal answers. An illegal observed answer is `INVALID`, not an unobserved trial.
3. A trusted evaluator must check command and state replays, authorization and time limits before committing the list of records. Use `pin()` on the parsed list, not on formatted file bytes. Preserve that commitment separately. Never adopt a claimed host pin just because the scorer accepts it. Missing or truncated trials have **no** full-panel score; see [scheduled outcomes](../codex-256-rua-scheduled-outcomes/README.md) for bounds instead.
4. Supply both pins in the scoring command. `profiles` counts episodes, condition marginals, four-bit patterns, the histogram at 0–4 passes, full-family and full-start coverage. `correct` counts accurate declarations, including correct negatives; `confirmed` requires physical success and `DONE`. Declaration arrays are in `DONE`, `FAILED`, `INVALID` order. `feedback.rate` is null if no family qualifies. The scorer checks consistency, not authenticity, sensor access or real-time deployment.
