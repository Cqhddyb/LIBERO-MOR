# Same strict success rate, different successes? / 总分相近，成功的是同一批吗？

[Registration](../2026-12-30-codex-311-rua-live-interface-pairs.md) · [Paired counts and intervals](transfer-pairs.json) · [Reader](../../../scripts/vla_diag_rua_interface_pair.py) · [Tests](test_pair311.py)

**232 of 584 matched outcomes changed** even though the strict counts differed by only two. The [boolean supervisor](../codex-300-rua-live-split/README.md) always waited. The [named-skill supervisor](../codex-309-rua-named-skills/README.md) always retried. The same Qwen3-VL-8B-Instruct checkpoint made both sets of decisions. Neither constant action demonstrates that the supervisor can tell when to intervene.

**中文速读**：146 个相同复位，各交叉两条相反指令与两次不同首派。严格完成从 279 降至 277，实际有 117 局从成功变失败、115 局反向翻转。两边都有搬运见证的成功为 **0**，不是两边都没有成功。两组各有 1 次第二问平局，发生在不同位置，均计入 584 的分母。每组实发的 1,751 段全部按时交还，各有 1 段因平局未发。交还正确不等于重试合理。下方第一条命令可直接复算，不用显卡、模拟器或原始图像。

## Two complete live transfer runs

Left = boolean, right = named. Columns are counts on the same 584 positions. Differences are right minus left, in percentage points. Intervals resample 146 **whole resets**, all four cells together, 10,000 draws with seed 311 (nearest-rank 2.5th and 97.5th percentiles).

| Event | Left | Right | Both | Left only | Right only | Neither | Difference [95%] |
|---|---:|---:|---:|---:|---:|---:|---:|
| Strict joint finish | 279 | 277 | 162 | 117 | 115 | 190 | −0.34 [−1.37, +0.51] |
| Finish with transport witness | 279 | 113 | 0 | 279 | 113 | 192 | −28.42 [−31.34, −25.51] |
| Low-impact finish | 278 | 276 | 162 | 116 | 114 | 192 | −0.34 [−1.37, +0.51] |
| Retry first object | 0 | 584 | 0 | 0 | 584 | 0 | +100 [+100, +100] |
| Correct second destination | 583 | 582 | 581 | 2 | 1 | 0 | −0.17 [−0.86, +0.34] |

- **What matched?** Both runs had the same first commands, first return state, user goal and ordered front/wrist images at tick 280. For each of the 292 prefixes the images also matched across opposite goals. Every first decision differed. There were **zero** shared continuations to tick 560. Three second replies differed *after divergence*, not on demonstrated identical second inputs.
- **Which successes moved?** Of 582 positions with valid answers on both sides, 116 passed strictly only on the left and 114 only on the right. Two positions with a tied answer contributed one more each. A tied reply ends the path before the next block; it is not a lost return. Each run completed 583 paths. These are comparisons between two live policies, **not** the [same-second-destination wait controls](../codex-309-rua-named-skills/README.md#transfer-every-delivery-was-retried).
- **What transferred?** Holding the instruction fixed, both first dispatches passed strictly on 0/292 pairs on the left versus 63/292 on the right; low impact 0 versus 62, witnessed 0 versus 0. Holding the first dispatch fixed, neither run passed both opposite instructions on any pair. Neither passed all four on any reset.
- **What does a witness add?** A successful placement does not certify the requested retry. In 164 right-hand strict finishes, retry transport was not confirmed. Keep these task successes. A witness is evidence about execution, not a substitute for the task predicate.

The fixed skills use privileged geometry; the supervisor sees only the instruction and current views at the two decisions. This is controlled delegation, not a free-form agent or a new holdout. Wording, answer representation and host lifecycle changed together. The intervals describe this panel, not independent tasks, equivalence, architecture, training coverage or a speed ranking.

## Reproduce or compare your own logs

```sh
python -B -I -S experiments/shared/codex-311-rua-live-interface-pairs/audit311.py verify
python -B -I -S -m unittest discover -s experiments/shared/codex-311-rua-live-interface-pairs
```

The [archive audit](audit311.py) first reruns both historical readers and independent recounts, then verifies the join, all marginal counts and the saved report. It checks recorded replay evidence; it does not run physics again. Expected report digest: `345e9b79e9d6ee6f3a5debc1ac868d91eb103d5439ed3187d4320f6eca2b5919`.

For a new experiment, freeze each participant identity and retain both trusted plan digests **before** collection. Use one host profile throughout the new comparison ([301](../codex-301-rua-live-entry/README.md) or [305](../codex-305-rua-live-camera/README.md)). Complete the host and participant audits including replay. Give the reader two original `ledger.json` files from the same complete panel, not summary cards or the historical compressed archives:

```sh
python -B -I -S scripts/vla_diag_rua_interface_pair.py \
  --left "$LEFT/ledger.json" --left-plan "$LEFT_PLAN" \
  --right "$RIGHT/ledger.json" --right-plan "$RIGHT_PLAN"
```

The generic reader checks the host evidence, not the provenance of arbitrary worker binaries. It rejects incomplete panels, mismatched first views, changed second views on identical paths, and inconsistent outcomes for identical commands. Do not pool development and transfer.
