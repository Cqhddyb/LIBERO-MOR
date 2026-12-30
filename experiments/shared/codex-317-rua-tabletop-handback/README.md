# Can the same request lead to two different states at hand-back?

[Registration](../2026-12-30-codex-317-rua-tabletop-handback.md) · [Results](readiness.json) · [Branch index](branches.json.gz) · [Window reader](../../../scripts/vla_diag_rua_tabletop_handback.py) · [Cross-check](read317.py)

**Yes on 162 of the 164 tabletop resets.** On the other two, the final demonstration succeeded but one first delivery was not confirmed at the actual hand-back. Do not use an episode's final state as the label for an earlier decision. These are measured control histories, not new agent runs or a claim that a mistake can be repaired.

## Physical evidence at the first return

The [paired kit](../codex-307-atlas-sorting-kit/README.md) admits a reset only if both target assignments have demonstrated finishes. We keep all 164 such resets, in the exact order of the [native policy panel](../codex-310-atlas-tabletop-policies/README.md). For each of the two first deliveries, check ticks 271–280 for an uninterrupted bin predicate and no monitored finger contact on any of five bodies. If both bins pass, mark ambiguous; if neither, mark unconfirmed. Confirm direct support and the absence of the opposite predicate separately. Never deduce the bin from the commanded direction.

| Table | Resets | Confirmed first deliveries / recorded | Opposite confirmed bins on the two branches | Same-instruction pairs with opposite states |
|---|---:|---:|---:|---:|
| Main | 45 | 88 / 90 | 43 | 86 / 90 |
| Kitchen | 45 | 90 / 90 | 45 | 90 / 90 |
| Living | 34 | 68 / 68 | 34 | 68 / 68 |
| Study | 40 | 80 / 80 | 40 | 80 / 80 |
| Total | 164 | 326 / 328 | 162 | 324 / 328 |

Every confirmed delivery also had direct support, no opposite predicate in the window and the bin its first skill aimed at. The two exceptions were main-table slots 128 and 129, tray-first direction (source controls 246 and 248). Both had finger contact in the window. Both still passed the original final demonstration. Neither is relabeled from that later outcome.

Crossing each of the 328 recorded starts after delivery with both user goals yields **656 intent positions**: 326 ready, 326 wrong bin and 4 unconfirmed. This is not 656 separately executed trials or new meanings. The first four resets account for 8 confirmed branches and 16 positions; the remaining 160 account for 318 confirmed branches out of 320 and 640 positions. Separately, of 11 resets excluded by the original motion screen, five also had opposed first deliveries. They stay excluded. The other five reset exclusions have no motion record.

## Why frame choice still matters

| Window ends at | Age at hand-back (20 Hz) | Confirmed / 328 | With finger contact / 328 | Opposed resets / 164 |
|---|---:|---:|---:|---:|
| 220 | 3 seconds | 0 | 328 | 0 |
| 260 | 1 second | 326 | 2 | 162 |
| 280 | current | 326 | 2 | 162 |

At 260 and 280 every recorded location label matched individually. This does **not** establish that the camera frames or agent decisions were identical. At 220, all windows still included contact. It would be wrong to label a pre-release view with a future outcome or to claim a model cannot infer the direction from it. These are physical event windows, **not images**.

**Next gate, not a result:** verify the actual ordered front/wrist images at hand-back, measure equal-budget wait and retry continuations at both second destinations and verify that both choices are possible before using [the required-switch test](../codex-313-rua-required-switch/README.md). None of those counts can be filled from a 560-tick demonstration. `handback_views`, `equal_budget_branches`, `eligible_switch_pairs` and `score` are intentionally null.

## Recompute / 复核

```sh
D=experiments/shared/codex-317-rua-tabletop-handback
python -B -I -S -m unittest discover -s "$D"
python -B -I -S "$D/read317.py" verify
```

Python 3.10+, standard library. The reader verifies all 350 [267 demonstrations](../codex-267-atlas-tabletop-witness/README.md), binds the original 307 screening index and 310 request order, and checks the windows against a separate streak counter and the [288 hand-back rule](../codex-288-rua-handback-window/README.md). Expected card `f71dcb7d50b7d7b5b5fdf04174fd63936a0ebba513e620fee9dd947c627dd0b1`, index `7dc40c6ecfe02f48f9c25b59c8bf80cb995fbeb066e099c66c63057bbb4d9f6a`.

**中文边界：** 双向示范最终都成功，不代表到交还时已经有可供上层区分的两种状态。四桌面共 324 对同指令具备相反且已确认的首派结果，不等于 324 对都必须切换才能完成。不能剔除另外四对，也不能把早一秒标签相同当成可复用旧图的证据。
