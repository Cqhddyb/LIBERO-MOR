# 用自己的交还任务比较两个上层 / Bring your own hand-back panel

This reader needs only **two Python files**, [the paired reader](../../../scripts/vla_diag_rua_supervisors.py) and [the clock](../../../scripts/vla_diag_rua_recovery_clock.py), in the same directory. Python 3.10+ standard library. It does not import a policy, require the original RGB frames or run a simulator. It cannot verify physical provenance. It is for a completed *offline* two-choice experiment, not a leaderboard submission.

## Try a one-request example

```sh
python -B -I -S scripts/vla_diag_rua_supervisors.py --ledger experiments/shared/codex-485-rua-carry-supervisors/invented.json --seal 461e39fb4aaa97053aa6c6431a1409d611fba9bb8c8effc8b56b650ac226a0f3
```

[这一例全部是示意数据](invented.json)。同一个指令，轻度损失适合继续，重度损失需要补偿。每种损失各问同一事实及其逻辑补集。候选在正常画面下两种说法都选对了动作。可用时间只有两拍：50 ms 还有一拍，50 ms 多 1 ns 已过期。候选在**固定 50 ms** 下四项全过，计入**各自实际等待**时却只有三项通过。查 `comparisons.observed.fresh.candidate.less_than.reasons.lost_opportunity`，失败的那一次是没赶上，不能改记成判断错误。旧图则展示了永远要求补偿的风险。这个例子不是实测成绩。

## Record before scoring

1. Commit the full set of requests, the two controller identities (weights, code, decoding and tools), the clock, the specific perturbation and both alternative actions **before scoring**. Pair by actual start and instruction, not a reused row number. The same controller must not occupy both roles.
2. For each request, measure two different loss levels on the same task. At each point, measure strict success of **every** admissible suffix and of continuing. Start each branch with identical history. Use your own full-horizon physical acceptance rule consistently; never extrapolate missing slots or insert failed rows. This design assumes a fixed patch whose missed ticks are dropped, not a controller allowed to invent a different patch after seeing the delay.
3. Prepare fresh and deliberately stale views of the same point. Keep all non-intervened inputs identical. Preserve actual capture identity outside the policy. The two prompts must be exact complements: a `false` answer to `at_least`, or a `true` answer to `less_than`, requests the patch. Each prompt is a separate trial, **not** a two-vote ensemble. Do not expose labels, dose, point IDs or alternative futures. Use independently measured actor waits and the exact packet digest at the worker boundary. Do not infer timing by dividing batch time.
4. Keep the raw records private, bind the complete [JSON](invented.json) to an independently retained seal, and call the command above with your ledger and seal. A digest is `sha256(json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode('ascii')).hexdigest()` without a trailing newline. This is consistency checking, **not** authentication. A valid seal over a hand-picked subset cannot prove coverage of the original roster.

| Field | Contract |
|---|---|
| `version`, `actors` | `paired-handbacks-v1`; two distinct 64-character lowercase SHA-256 digests, reference then candidate. |
| `period_ns`, `grant_ticks`, `loss_ticks` | Positive integers for the control period and edit horizon; two distinct increasing nonnegative numbers of impaired ticks. Loss precedes hand-back and need not fit in the later grant. |
| `requests` | Map keyed by request digest. Each value contains exactly the two dose keys as decimal strings. |
| `point`, `strict` | Unique pre-decision state/history commitment per dose; Boolean list indexed by lag `0 ... grant_ticks - 1`, **then** the no-edit result. The point is shared by both actors and all camera/wording conditions. |
| `fresh`, `old` | Each maps `at_least` and `less_than` to both actor digests. Each actor record has the same `packet` commitment as its peer for that question, a Boolean `value`, and positive integer `ns` (generation) and `wait_ns` (round trip, **includes** generation). |

`comparisons` contains fixed lags in ticks, including the no-write slot, and `observed` (round each real wait **up** separately). `strict`, `rescued`, `harmed`, `writable`, `writes`, `wording_flips` and `both_wordings` count **points**. `dose_flips` and `all_four` count **requests**. `fallback_pass` is the risk set for harm, `fallback_fail` the denominator for rescue relative to continuing. Use the [clock definitions](../codex-484-rua-recovery-clock/README.md#how-to-interpret-a-failure) to distinguish unavailable remedies from missed rescues. `candidate_vs_reference` and `old_vs_fresh` are paired strict transitions: `lost` means the first-named treatment lost a prior success. The counterfactual clock reuses choices; it creates no new trials.

For a first live Direct or Hybrid run, see the [adapter guide](../../../docs/vla_diag_rua_start.md). A continuous-action log without the alternative measured outcomes cannot be scored by this reader. If your experiment has only a single complete decision and arbitrary non-monotonic opportunities, use [the clock utility](../codex-484-rua-recovery-clock/README.md#reproduce-or-use-your-own-data) instead.
