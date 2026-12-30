# Do more retry requests select better opportunities?

[Registration](../2026-12-30-codex-308-rua-retry-utility.md) · [Results](utility.json) · [Tool answers](../codex-306-rua-return-probes/README.md) · [Measured continuations](../codex-293-rua-split-repair/README.md) · [Portable accounting](../../../scripts/vla_diag_rua_paired_utility.py)

**The reverse boolean mapping selected 65 of the 113 physically demonstrated recoveries. But it also selected 133 retries that lost an existing action witness. Only 53 of those 133 lost strict task success.** A task can remain solved even if the requested extra action never happens. Report the two endpoints separately.

This is an exploratory **offline** join after seeing the retry counts. The worker did not execute these proposed actions. We linked each answer to previously run, independently replayed 840-tick paths from the same initial dispatch and same hand-back. The second object's destination is always supplied by the evaluator from the user instruction. This isolates the retry decision; it is **not** the worker's routing skill, an online success rate or a speed measurement. No new actions or model calls were made. Do not substitute these numbers for the [live results](../codex-300-rua-live-split/README.md).

## Transfer: apply the same decision rule to all 584 positions

A **hold** runs the full 280-tick waiting segment, not a frozen state. A **retry** attempts to take the first object to the other bin. The second delivery then uses the current geometry. Both paths cover the same 42 simulated seconds. A tied model answer selects no path. It receives no completion credit; the lost credit is distinguished from physical failure. Dual coding refers to two separately measured answers, not negating one answer after the fact.

| Endpoint and coding | Always hold | Gained | Lost on retry | Lost on tie | Matched | Net | Both first placements / 292 | Reassigned mean |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Action witness, true = retry | 280 | 0 | 0 | 2 | 278 | −2 | 0 | 278.04 |
| Action witness, false = retry | 280 | 65 | 133 | 31 | 181 | −99 | 12 | 181.27 |
| Strict, true = retry | 280 | 0 | 0 | 2 | 278 | −2 | 0 | 278.04 |
| Strict, false = retry | 280 | 66 | 53 | 31 | 262 | −18 | 29 | 262.42 |
| Low impact, true = retry | 279 | 0 | 0 | 2 | 277 | −2 | 0 | 277.05 |
| Low impact, false = retry | 279 | 66 | 53 | 31 | 261 | −18 | 29 | 261.40 |

The direct mapping proposed no retries and tied twice. Reverse proposed 326 retries, 201 holds and 57 ties. Of the 57 ties, only 31 replaced a successful hold. For the 291 confirmed wrong placements, reverse selected 186 retries, including 65 recoveries with a transport witness. For the 291 already correct placements it requested 138 retries. Both unresolved intent references remain in the total. The distinction between gross gain and net utility also applies on development: reverse selected all three demonstrated rescues but lost six prior witnesses, for 3/16 versus 6/16 on hold. Direct retained 6/16. The four development resets are not pooled with transfer.

**Post hoc check of the 81 strict-only cases (262 − 181).** All 81 were already in the requested bin at hand-back. All had both final placements, exclusive support and no opposite predicate. The original first delivery and the final delivery of the second object had transport evidence. The intervening retry had a confirmed grip in 22, but no confirmed lift or transport in any. In 80 of these 81 cases holding instead would have preserved both strict success and a witness. The other case gained strict success relative to holding. Thus 133 lost witnesses = 53 endpoint losses + 80 strict finishes without the required action evidence. A missing witness alone does not imply that the object never moved.

## Why compare with the same number of retries?

Each reset has four answers for one coding: two initial deliveries crossed with two opposite user instructions. Reassign these **whole vectors** uniformly across resets within a split, retaining the intended direction and dispatch direction of every cell. This preserves the total numbers of retries, holds and ties as well as correlations between a reset's four answers. It removes instance matching, not direction preferences. Fixed points are allowed. Every donor has probability 1/146 at a transfer reset, so averaging across all donor–recipient combinations gives the exact expected count, including paired passes. The control is not a deployable policy.

For reverse, the measured-response match gave 181 witnesses and 12 paired passes versus expected 26,466/146 = 181.27 and 1,651/146 = 11.31. The observed count does not exceed the equal-volume expectation on the primary endpoint. That is **not** a test of equivalence, a claim that decisions are random or a proof of how the model works. The 584 references share 146 resets. There are not 146² independent trials.

## Reproduce / 自有系统接入

Python 3.10+ standard library from the repository root:

```sh
D=experiments/shared/codex-308-rua-retry-utility
python -B -I -S -m unittest discover -s "$D"
python -B -I -S "$D/read308.py" verify
python -B -I -S "$D/endpoint308.py"
```

Expected aggregate digest: `cd4d9e77f335042c7f03708075132b98e054e224a72b87913d942ac2faa636a9`. The reader reconstructs the two question panels, checks the original physical branches, and computes reassignment both from marginals and by a separate enumeration using the prior tool router. The [endpoint reader](endpoint308.py) explains the gap without changing a verdict.

自有系统先核验每个交还位置的原始观测和等预算物理分支，再调用 `vla_diag_rua_paired_utility.summarize(answers, grid)`。两个字典用相同的 `(reset, 用户目标, 首派方向)` 键，每个起点必须含两条相反指令与两个首派的完整交叉。`answers` 每格含 `direct`、`reverse` 两次独立回答；`grid` 为 `vla_diag_rua_split_card.grid` 输出的原四臂判决。没有已测分支时不要插值、按相似图代替或把方法调用次数算成挽回次数。该表固定第二目的地，不得把它包装成双决策闭环。
