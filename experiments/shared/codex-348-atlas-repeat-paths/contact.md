# A hand on the basket is not a brush against a bystander

[Study 348B](../2026-12-31-codex-348-atlas-repeat-paths.md) · [Full card and witnesses](contact.json) · [Reusable reader](../../../scripts/vla_diag_atlas_contact_cost.py) · [Independent recount](audit_contact348.py) · [Repeated actions](README.md)

**16 次低影响通过而严格未过，全是末窗手指碰接收器，且全程没有机器人触碰旁物的记录。** 反过来，10 次严格成功没过低影响。允许碰到篮子与允许轻蹭旁物应分列，不能把二者统称为“擦碰获救”。

## Which criterion changed the verdict?

Same 820 clean single placements per policy (205 starts, 30 grounded goals, 116 goal × work-surface cells, 280 steps each). All 1,494 requests per policy are checked before selecting the singles. Exclude the 674 dual requests per policy and the 24 unmatched historical singles, not failures. This is a retrospective rereading of [278](../codex-278-atlas-outcome-coverage/README.md), not additional rollouts. Each cell below shows **requests / goals / goal–surface cells** with at least one hit at the relevant level.

| Last 10 ticks: goal continuously true, and … | MolmoAct2 | TBD-VLA | Both / Molmo only / TBD only / neither (requests) |
|---|---:|---:|---:|
| **Strict**: no monitored finger contacts | **176 / 22 / 52** | **79 / 22 / 35** | 33 / 143 / 46 / 598 |
| Relaxed: only the intended receiver may have finger contact | 180 / 22 / 52 | 91 / 23 / 37 | 42 / 138 / 49 / 591 |
| Tolerant: no target finger contact and low bystander impact over all 280 ticks | 173 / 22 / 51 | 88 / 23 / 36 | 38 / 135 / 50 / 597 |
| Released: no target finger contact, no other checks | 186 / 22 / 53 | 94 / 23 / 40 | 48 / 138 / 46 / 588 |

**Strict remains primary.** Low impact limits robot contact with any bystander to a **union of at most two sampled ticks**, and each bystander to at most **10 mm** translation and **10°** tilt away from its initial pose at every recorded sample. A basket is the receiver when requested, a bystander for a plate request. Region names are resolved to physical bodies before testing. Tilt does not measure yaw. A pass is not a safety certificate.

- Strict ∩ tolerant: 169 and 76. **Tolerant only:** 4 and 12, all receiver contact without any recorded bystander touch. The only low-impact success with a bystander brush (one tick, MolmoAct2) was **already strict**. Tolerant happened to be a subset of relaxed here; the rules do not guarantee that.
- **Strict only:** 7 and 3. MolmoAct2 exceeded time alone 3 times, translation and tilt twice, time and translation once, and all three limits once. TBD-VLA exceeded time alone once, translation alone once and time plus tilt once. For released finishes, a duration-only check would falsely admit 2 and 1 extra, and a pose-only check 3 and 1 extra, relative to the specified low-impact rule.

## Duration is not displacement

All requests, including failures. The split is by **any robot part** contacting the three bystanders combined and by maximum motion of **any** bystander. The moving object need not be the one contacted. Parentheses count strict successes.

| Ticks with contact | Molmo within | Molmo outside | TBD within | TBD outside |
|---|---:|---:|---:|---:|
| 0 | 389 (168) | 40 (2) | 370 (76) | 21 (1) |
| 1–2 | 10 (1) | 0 (0) | 5 (0) | 3 (0) |
| ≥3 | 45 (3) | 336 (2) | 64 (1) | 357 (1) |

On `atlas-transfer-v1--main--popcorn--porcelain_mug--s0--bp`, TBD-VLA recorded just two ticks on the **unused basket**, whose maximum motion was 40.09 mm and 30.07°. It did not complete the placement. Conversely, 109 trials had ≥3 contact ticks but stayed within the motion limits. These are cumulative ticks, not necessarily consecutive. **61** trials with no recorded direct robot–bystander contact still crossed a motion limit. The summaries do not resolve the time or cause of movement, contact between samples or indirect interactions. Do not call these 61 cases robot pushes.

The robot had more bystander ticks than the fingers in 129 and 187 trials, including 10 and 11 with no finger contact on bystanders at all. The card's `by_role` splits unused graspable, unused receiver and spare mug, each over all 820 trials; never add these counts to form an episode count. `any_bystander_run3` is an **episode** flag: at least three consecutive ticks of finger contact on *any* bystander. `brief_or_discordant` includes every episode with 1–2 robot ticks or disagreement among the three endpoints (21 and 23). `cost` and each `parts` entry are `[ticks, max_mm, max_deg]`; maxima can occur at different times. `end` names non-target contacts only; consult `terminal_finger_ticks` for all bodies.

## How sensitive is the low-impact readout?

The 36 combinations of contact cap 0/1/2/5, displacement 5/10/20 mm and tilt 5/10/20° give **172–174** and **88–89** finishes. Covered goals stay at 22 and 23; cells stay at 51 and 36. Bounds apply only to these records and this grid. The default stays 2 / 10 / 10. `by_goal` also lists the exact non-dominated triples for released finishes overall and per surface. Each is witnessed by **one actual trial**. Empty lists denote no eligible finish. Near-zero floating-point differences can create distinct triples: do not interpret machine-scale differences as physical improvements. The frontier uses raw unrounded values, the pass test retains the legacy 1e−9 pose tolerance.

## Run it

From the source root with Python 3.10+ (standard library, no simulation):

```sh
D=experiments/shared/codex-348-atlas-repeat-paths
python -B -I -S "$D/contact348.py"
python -B -I -S "$D/audit_contact348.py"
python -B -I -S "$D/test_contact348.py"
```

For another native policy, use the [same pinned plan, event ledger and complete raw single-placement array](README.md#recount-and-score-another-policy). Use the original high or low Atlas scene compiler and exact registered instructions. Only the evaluator holds these inputs. No score from a list of successes, an incomplete body set or unanchored replay.

```sh
python -B -I -S scripts/vla_diag_atlas_contact_cost.py plan.json.gz events.json.gz trials.json.gz \
  --plan-pin "$DESIGN_SHA256" --events-pin "$VERIFIED_EVENTS_SHA256" --out contact-card.json
```

`--check` compares against an existing card. Each pair's `left` and `right` are explicit. A single policy has no peer contrasts. The reader checks bindings and consistency, not the authenticity of a new submitter or the correctness of someone else's simulator. There is no timing or leaderboard comparison here.
