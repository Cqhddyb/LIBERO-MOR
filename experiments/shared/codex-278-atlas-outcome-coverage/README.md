# Two policies cover 22 of the same 30 possible single-object goals each. Where do they work?

[Registration](../2026-12-29-codex-278-atlas-outcome-coverage.md) · [Matched roster](plan.json.gz) · [Flat events](events.json.gz) · [Card](card.json) · [Portable scorer](../../../scripts/vla_diag_atlas_outcomes.py) · [Source recount](export278.py)

Both policies finish **22/30** single-object goals at least once, but those are not the same 22 goals. MolmoAct2 finishes **10/30** on every surface where that goal was tested, TBD-VLA **0/30**. Neither finishes any of the 30 on every start. The first statistic answers whether a policy *can sometimes do it*, not whether it can reliably repeat it.

## Single placements, 820 requests per policy

| Observable | MolmoAct2 | TBD-VLA |
|---|---:|---:|
| Strict at the end | 176/820 (21.5%) | 79/820 (9.6%) |
| Equal weight per meaning, then per surface | 26.0% | 9.9% |
| Goals with any strict finish | 22/30 | 22/30 |
| Goals with at least one strict finish on each tested surface | 10/30 | 0/30 |
| Of those tested on two / four / six surfaces | 6/8 · 4/16 · 0/6 | 0/8 · 0/16 · 0/6 |
| First confirmed during the episode | 191/820 | 113/820 |
| No longer strict at the end, given confirmation | 15/191 | 34/113 |
| Held for 20 further ticks, given time to check | 181/184 | 97/107 |
| Not strict at the end despite passing that check | 14/181 | 29/97 |
| Low-impact finish | 173/820 | 88/820 |
| Strict only / low-impact only | 7 / 4 | 3 / 12 |
| First pass / extra close / confirmed regrasp / light contact among low-impact finishes | 69 / 100 / 34 / 1 | 33 / 50 / 27 / 0 |
| Bystander finger contact on ≥3 consecutive ticks | 363/820 | 407/820 |

* **A concrete example.** MolmoAct2 placed the pudding on the plate at least once on all four tested surfaces: kitchen 1/9, living room 2/9, main 4/9, study 6/8. One kitchen hit is not nine. The number of opportunities differs across surfaces; `--goals` exports every numerator and denominator. The equal-weight statistic first averages requests in each (goal, surface) cell, averages the tested cells per goal, then averages goals. No untested surface enters as a zero.
* **Common successes.** Of 30 goals, 19 had at least one success by each policy: 14 on at least one identical request, two on the same surface but different requests, three on entirely different surfaces. Each alone solved three goals and neither solved five. Of the 820 requests, 33 passed for both, 143 for MolmoAct2 only, 46 for TBD-VLA only, and 598 for neither.
* **First versus final.** Strict requires the requested predicate and no monitored finger contact over the last ten ticks. First confirmation uses the first such streak anywhere. The next 20 ticks are checked only if available (seven and six missing). `lost_by_end` is a final-window mismatch, not evidence of object drop or of continuous stability up to that point. Even a passed 20-tick check need not persist.
* **Low impact is a separate test.** Require the final goal and target release plus at most two robot-contact ticks in union on bystanders, each within 10 mm and 10° over the episode. A strict ending can still involve earlier collateral motion. Grasp and contact tags can overlap. An extra close is not evidence of another stable grasp. See [event rules](../../../scripts/vla_diag_atlas_metrics.py).

## Joint placements, 674 requests per policy

| Final strict | MolmoAct2 | TBD-VLA |
|---|---:|---:|
| Both placements | 3/674 | 2/674 |
| Split destinations | 2/600 | 0/600 |
| Shared destination | 1/74 | 2/74 |
| Distinct goals with any finish | 3/320 | 2/320 |
| At least one finish on each tested surface, repeated goals only | 0/214 | 0/214 |

The five strict outcomes are on different requests and different conjunctions, all on the floor. Neither partial placements nor component successes count. This floor in performance cannot establish a mechanism or a ranking. The 600 and 74 are subsets of 674. The [244](../codex-244-atlas-joint-breadth/README.md) and [245](../codex-245-atlas-native-complement/README.md) panels describe local progress separately.

## How long did the controller wait?

| Policy · budget | Calls | Simulated s | Control wall s | Wall − simulated s | Blocked s (inside wall) |
|---|---:|---:|---:|---:|---:|
| MolmoAct2 · 280 | 22,960 | 11,480 | 19,856.95 | +8,376.95 | 15,850.24 |
| TBD-VLA · 280 | 19,680 | 11,480 | 8,946.78 | −2,533.22 | 4,939.03 |
| MolmoAct2 · 560 | 37,744 | 18,872 | 30,163.93 | +11,291.93 | 23,423.26 |
| TBD-VLA · 560 | 31,678 | 18,872 | 13,255.01 | −5,616.99 | 6,678.53 |

These are sums of 20 Hz lockstep windows, excluding reset, warm-up and replay. A negative gap does not imply zero waiting. The card also gives prefix costs through first confirmation, including cases later lost. Those prefixes are conditional on reaching the event and do not match requests across models. Native blocks are 10 and 12 ticks, with differing hosts and response profiles. These are **not** live Pace, isolated model latency or an architecture ablation.

## Recount or integrate / 本地复算与接入

From the repository root with Python 3.10+, no model, simulator or network. Choose a new destination for `--goals`. For the portable ZIP run the shorter commands in `RUN.txt` after extraction.

```sh
D=experiments/shared/codex-278-atlas-outcome-coverage
python -B -I -S scripts/vla_diag_atlas_outcomes.py "$D/plan.json.gz" "$D/events.json.gz" --pin 4c572ffe7338d5bd293e898eade8fc927115579da34744743e27577789dd9f54 --check "$D/card.json" --goals goals.json
python -B -I -S "$D/audit278.py"
python -B -I -S "$D/test_outcomes278.py"
python -B -I -S "$D/plan278.py"
# Optional full rebuild from public upstream receipts: also needs NumPy and Pillow.
python -B -I "$D/export278.py"
python -B -I -S "$D/kit278.py" Atlas-Outcomes-278.zip
```

**在无 GPU 的新机器上：** 解压后先运行 `python -B -I -S audit278.py`，再按 `RUN.txt` 复算并导出 `goals.json`。`strict` 是末窗成功，`first` 是首次确认的时钟，并非首次尝试；`strict20` 没有足够随访时必须为空。`repeat_each_surface` 只要求在每个测过的工作面上各成功一次，并不是每次都成功。首次接入自己的策略要在收集结果前冻结独立名册，不能用示例身份或历史回放冒充新模型。这里只提供离线核验，不负责启动仿真或认证第三方日志。

1. **Trusted evaluator only.** Use a new independently registered design. The example `plan.json.gz` is a compact evaluator roster, not a simulator kit. The [native start guide](../codex-236-atlas-native-start-kit/README.md) covers a subset. Keep only the intended complete intersection in `requests` and supply a new `ledger` digest of the reviewed inventory. Set `peers` to one or more profiles, each with `identity` (policy revision, adapter digest, reset seed) and `block` (executed steps per query). Freeze `pin(plan)` independently before collecting outcomes. The policy must not receive the evaluator plan, keys, events or judges.
2. **Bind evidence.** The log has `plan` (that digest) and `observations` mapping each peer to one list, one entry per request. Use `key(request, peer)` for the native key. `raw` commits to the original receipt; `replay` to independently verified physics. `reset` commits to reset `trace`, handover `end` and camera digests `rgb` as in `source233.observation`. Reuse it across assignments of one start, never across starts. Verify this upstream; hash-shaped strings cannot authenticate data. Check per-tick contact, goal and pose evidence before projecting Booleans. `quality` is the four single-placement tags or null for joint tasks.
3. **Count time once.** `full` and `first` contain integer `ticks`, `calls`, `wall_ns` and `blocked_ns`. Only `first` may be null if never confirmed. `strict20` is null without a complete follow-up. A policy missing any registered request is not scored; never convert missing observations to failures. Use the same CLI with the new plan, log, trusted pin and `--out new-card.json`, not the archived `--check`.

**Scope.** [262](../codex-262-atlas-placement-inventory/README.md) has 1,518 unique measured requests; 24 do not have both policies. The matched intersection has 1,494 designs on 300 starts, not 1,494 independent tasks. Grounded goal sets, not short codes, define meanings. All data are reused from measured clean runs, including pilots once. Pairing checks the initial physical state and views, not post-reset observations. No change to Core/Pace, no OOD attribution and no new inference. Independent recount checks the projected observations, not the private physics arrays.
