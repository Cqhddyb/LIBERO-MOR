# Does trying again broaden the set of tasks a policy finishes?

[Contact audit](contact.md) · Separate the intended receiver from the three bystanders, and distinguish brief contact from small movement on these same trials.

[Registration](../2026-12-31-codex-348-atlas-repeat-paths.md) · [Card](card.json) · [Scorer](../../../scripts/vla_diag_atlas_repeat_paths.py) · [Archive reader](archive348.py) · [Independent arithmetic](audit348.py)

**有些目标只在重复动作后做成，但再次合爪不等于重新抓住。** MolmoAct2 和 TBD-VLA 都在 30 个目标中完成过 22 个。分别有 5 和 7 个目标，所有成功记录在首次确认时都已出现重复合爪或再次稳定抓握。但其中每次成功都确实发生过再次稳定抓握的目标分别只有 1 和 2 个。不能从这些记录推出关掉重试会损失几题。

## Count the outcome first

The [original panel](../codex-278-atlas-outcome-coverage/README.md) has 1,494 paired requests per policy. We check it in full, then use all 820 clean single placements on 205 starts (30 predicates, 116 observed predicate × surface cells, six work surfaces). A second closure on any of the 674 joint requests may be for another object. The 24 unpaired early controls remain outside this comparison. These are **not new episodes**.

| Criterion | MolmoAct2 requests / 820 | Goals / 30 | Cells / 116 | Each surface / 30 | TBD-VLA requests / 820 | Goals / 30 | Cells / 116 | Each surface / 30 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Strict finish** | **176** | **22** | **52** | **10** | **79** | **22** | **35** | **0** |
| Strict, neither repeat by first confirmation | 77 | 17 | 27 | 1 | 44 | 15 | 22 | 0 |
| Strict, neither repeat anywhere | 70 | 16 | 25 | 0 | 33 | 13 | 18 | 0 |
| Original first pass | 69 | 16 | 25 | 0 | 33 | 13 | 18 | 0 |
| Original low-impact finish | 173 | 22 | 51 | 10 | 88 | 23 | 36 | 0 |

A goal needs one hit; “each surface” needs at least one on **each tested surface** for that goal, among goals tested on more than one surface. It does not require success on every start. The first two rows differ by **99 vs 35 requests**, but **5 vs 7 goals**. Even the direction of this comparison depends on what is counted. Of those requests, only 8 and 10 respectively are on goals without *any* no-early-repeat strict finish. The other 91 and 25 are additional wins on goals also seen without early repeats.

## Which event happened first?

`close` is a second confirmed positive gripper-command segment. `grip` is a second confirmed bilateral finger contact with the requested object. The [recorder](../../../scripts/vla_diag_atlas_metrics.py) requires three consecutive ticks for both onset and disengagement. A closure need not grip anything, and contact can break and return without a second closure. A repeat is **early** if its confirmation tick is no later than the first ten-tick strict confirmation, including that tick. This does not identify a drop, intention, recovery, or intervention effect.

| Among strict finishes | Neither at confirmation | Close only | Grip only | Both | Neither then, repeat later (subset of first column) |
|---|---:|---:|---:|---:|---:|
| MolmoAct2 | 77 | 64 | 3 | 32 | 7 |
| TBD-VLA | 44 | 23 | 1 | 11 | 11 |

**Where every observed strict hit had an early repeat** (full path sets in `by_goal`):

- MolmoAct2: milk → basket, milk → tray, red coffee mug → basket and alphabet soup → plate showed extra closure activity, **not** another stable grip. Porcelain mug → tray had both in all three hits.
- TBD-VLA: black bowl → basket or plate, popcorn → basket and milk → plate showed extra closures without a second stable grip. Milk → basket and popcorn → plate showed both. Butter → tray had one of each path: a second closure in both, an additional grip in only one.

There were also 15 and 34 first confirmations lost by the end, and 629 and 707 requests with no confirmation. Those 629 and 707 retain their actual full-window activity and time, but have no prefix or follow-up score. Passing a further 20 ticks is a separate check, not a substitute for the terminal judgment. `strata` exposes every observed first-to-final transition and its follow-up denominator.

**Low impact is not a superset of strict.** Strict tests the final ten ticks with no finger contact. Low impact requires the goal, target released, and, throughout the episode, at most two ticks of robot contact with bystanders and each bystander within 10 mm and 10° of its initial pose (tilt, not yaw). Strict-only / low-impact-only counts were 7 / 4 and 3 / 12. Original first pass additionally requires both endpoints, one closure and one grip, and no bystander contact. Two auditable examples:

- MolmoAct2 `living--chocolate_pudding--akita_black_bowl--s0--ap`: one tick of contact with a bystander mug (max 0.62 mm, 0.84°). Both criteria passed. It also had two closures and two grips. These are overlapping observations, not separate successes.
- TBD-VLA `main--milk--porcelain_mug--s0--br`: one closure, stable contact onsets at 46, 63, 171 and 199. First strict confirmation was at 126. The fingers touched the **basket** during three terminal ticks, not a bystander. This is the additional low-impact goal and not a strict finish.

## Equal draws in every cell

For `k` of the `n` recorded requests in a cell with `y` hits, the exact chance of missing all hits is `C(n−y,k)/C(n,k)`. Draw without replacement independently in each cell, using the same draws across criteria. For one goal, one minus the product of miss probabilities gives any-surface coverage; the product of hit probabilities gives every-surface coverage. Sum over goals. The difference between nested expectations counts goals witnessed **only** by early-repeat wins in that draw. It is not the expected number of successful retries. The minimum cell size is two, so we stop at two. Goals can still have different numbers of tested surfaces.

| Policy | Draws per cell | Expected strict goals | Without early repeats | Difference | Each surface: strict / without early repeats |
|---|---:|---:|---:|---:|---:|
| MolmoAct2 | 1 | 15.093 | 9.310 | 5.783 | 1.876 / 0.069 |
| MolmoAct2 | 2 | 18.197 | 12.639 | 5.558 | 4.957 / 0.208 |
| TBD-VLA | 1 | 8.750 | 4.597 | 4.153 | 0 / 0 |
| TBD-VLA | 2 | 13.395 | 7.543 | 5.852 | 0 / 0 |

`balanced` stores exact rational expectations. These are finite-panel descriptions, not new policy calls, future performance estimates or independent samples. No criterion has been changed by subsampling.

## Cost through confirmation and at the end

Means in seconds, on **the same terminal successes within each row**. Wait is included in control wall time. Final simulated time is 14 s throughout (280 ticks at 20 Hz).

| Policy · early repeat | n | First: sim | Wall | Wait | Wall − sim | Full: wall | Wait | Wall − sim |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| MolmoAct2 · no | 77 | 6.59 | 11.88 | 9.44 | +5.29 | 24.46 | 19.38 | +10.46 |
| MolmoAct2 · yes | 99 | 9.40 | 16.60 | 13.30 | +7.21 | 24.24 | 19.37 | +10.24 |
| TBD-VLA · no | 44 | 7.34 | 5.79 | 3.16 | −1.55 | 10.97 | 5.96 | −3.03 |
| TBD-VLA · yes | 35 | 10.29 | 8.19 | 4.45 | −2.10 | 11.13 | 6.05 | −2.87 |

Later confirmations allow more time for repeated actions. The groups differ in task mix, and native chunk lengths (10 and 12 ticks) and machines differ across policies. No subtraction estimates the effect of disabling retries. Lockstep excludes reset, warm-up and replay. A negative wall-minus-sim difference is compatible with substantial waiting.

## Recount and score another policy

Python 3.10+ standard library, from the repository root. No simulator or GPU.

```sh
D=experiments/shared/codex-348-atlas-repeat-paths
python -B -I -S "$D/archive348.py"
python -B -I -S "$D/audit348.py"
python -B -I -S "$D/test348.py"
```

For a new native entry, [freeze the design separately and validate the full event panel](../codex-278-atlas-outcome-coverage/README.md). The evaluator supplies a flat JSON array of the original `result` objects for **all and only** clean single placements, once per peer and request, not the enclosing shard, not just successes. Retain the original `physical.process`, `online.clock`, `key` and `replay` fields. Each row must match the canonical `raw` digest in the event log. Bind the digest of that log independently after receipt verification. The checker detects drift and inconsistency; it cannot authenticate the actor, reconstruct pixels or certify new physics from hashes.

```sh
python -B -I -S scripts/vla_diag_atlas_repeat_paths.py plan.json.gz events.json.gz trials.json.gz \
  --plan-pin "$DESIGN_SHA256" --events-pin "$VERIFIED_EVENTS_SHA256" --out new-card.json
```

Inspect `only_early_repeat_goals`, `by_goal[].surfaces`, `strict_clocks` and `strata`. Empty time windows have null elapsed time, not zero. There is no score for a missing trial. Never send the evaluator roster, receipts, or judge to the actor.
