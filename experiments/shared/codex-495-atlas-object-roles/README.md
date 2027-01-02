# The same object, two roles: grasp it when asked, leave it alone otherwise

[Protocol / 中文记录](../2027-01-02-codex-495-atlas-object-roles.md) · [Counts by work surface](card.json) · [Evaluator](../../../scripts/vla_diag_atlas_object_roles.py) · [Independent body-key recount](audit495.py)

**同一件 A，被点名时能抓住，换成“抓 B”时还能放过 A 吗？** 在茶几子集，MolmoAct2、TBD-VLA 各有 25/80 次抓住被点名物体；再要求换指令后原物体受扰不超限，结果是 **4/80 和 22/80**。这是同数，不保证同题。地面子集方向相反（31/80 和 14/80）。这是按工作面分层后的描述，不是对语言理解、物体偏好或架构的因果判断。

## What is paired?

Take two **different executions** from the same physical start, same initial images and same receiver: first ask for A, then separately ask for B. For the A direction, check for a stable grip of A on the A request and motion/contact of **A** as a bystander on the B request. Reverse the roles for the B direction. The other receiver gives another pair. This is not a mid-episode instruction change.

An alternative test checks grip of A and limited impact on **B in the same episode**. This asks a useful but different question: did the current execution disturb the other candidate? A controller that always goes for A may pass that test on A requests while also disturbing A on B requests. The two tests must agree when both directions have to pass, but can disagree on individual requests. `local_vs_reciprocal` gives the full overlap, with the same-episode test on the left.

| Unit and criterion | MolmoAct2 | TBD-VLA |
|---|---:|---:|
| Original strict placement, /820 | 176 | 79 |
| Original tolerant placement, /820 | 173 | 88 |
| Named object gripped at least once, /820 | 442 | 279 |
| Grip and **other** candidate within limits in this episode, /820 | 420 | 263 |
| Grip and **same** candidate within limits on the other request, /820 | **313** | **206** |
| Same-episode only / reciprocal only | 121 / 14 | 62 / 5 |
| Strict here and same object within limits when not named, /820 | 126 | 56 |
| Both objects gripped on their respective requests, /410 | 105 | 49 |
| Both gripped and each spared on its opposite request, /410 | 94 | 45 |
| Both requests end strict, /410 | 12 | 2 |

Of the 442 and 279 directed grips, 129 and 73 did **not** meet the opposite-role limit. Most had both >2 contact ticks and a pose excursion on the other request (123 and 70); 5 and 3 exceeded only contact time; 1 and 0 exceeded pose limits with no sampled direct contact. Of the 313 and 206 joint hits, only 1 and 0 required the short-contact allowance. A completely inactive policy would earn zero joint hits, even if it never touched a bystander. In the previously fixed [153-start subset](../codex-298-atlas-partner-triangle/README.md) the two-way counts change from 90 to 80 and 43 to 43 out of 306. This subset is **not** another sample.

**Definitions and limits.** The [original recorder](../../../scripts/vla_diag_atlas_metrics.py) confirms three consecutive bilateral finger samples. It does not identify the first object gripped, establish a lift, or imply placement. For the opposite role we apply the [existing limits](../codex-348-atlas-repeat-paths/contact.md) to this body alone: ≤2 sampled ticks of contact with any robot part (not necessarily consecutive), ≤10 mm peak 3D displacement and ≤10° peak tilt of its axis from reset across all 280 ticks. A short touch is acceptable only within both pose limits. “Untouched” means no recorded robot contact, not proof of no motion. Tilt is not yaw or a damage label. The original global tolerant grade additionally checks goal, release, all bystanders and their union of contact ticks. No grades are overwritten. No first-grasp claim, unobserved alternate outcome, causal diagnosis or hardware comparison follows.

## Recount or evaluate your own Atlas evidence

Python 3.10+ standard library, from the repository root. The primary reader verifies the [outcome plan](../codex-278-atlas-outcome-coverage/README.md), event identities, resets, full four-instruction groups, clocks, raw and replay commitments and registered physical bodies. The independent recount pairs by predicate, receiver and actual body name rather than assignment slots. Both use the **same** historical data (205 starts, six surfaces, 30 single goals, 20 Hz lockstep). The 820 directions reuse the four executions per start. All 1,494 requests per policy are checked before selecting singles. The 674 dual requests per policy and 24 unmatched early controls are excluded, not failed. No new simulation, inference or Core denominator.

```sh
python -B -I -S experiments/shared/codex-495-atlas-object-roles/archive495.py
python -B -I -S experiments/shared/codex-495-atlas-object-roles/audit495.py
python -B -I -S -m unittest discover -s experiments/shared/codex-495-atlas-object-roles
```

For a new evaluation, use the **same three inputs** as the [instruction-specificity reader](../codex-482-atlas-instruction-specificity/README.md): the precommitted plan with complete placement quartets, verified full event log and array of raw single `result` receipts including failures. Keep these evaluator-only. Supply the independently stored canonical plan and event digests, not compressed file hashes. The tool cannot authenticate policy identity. An empty conditional denominator has `rate: null`.

```sh
python -B -I -S scripts/vla_diag_atlas_object_roles.py plan.json.gz events.json.gz trials.json.gz \
  --plan-pin "$DESIGN_SHA256" --events-pin "$VERIFIED_EVENTS_SHA256" --out roles.json
```
