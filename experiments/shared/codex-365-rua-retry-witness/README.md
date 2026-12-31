# 重试是否真的挽回了任务？ / Was the retry a repair?

[事后登记](../2026-12-31-codex-365-rua-retry-witness.md) · [332 原始评测](../codex-332-rua-tabletop-transfer/README.md#full-qwen3-vl-8b-instruct-result--4040-blocks) · [361 交换对照](../codex-361-rua-return-exchange/README.md) · [过程卡](card.json) · [读者](../../../scripts/vla_diag_rua_retry_trace.py)

**同样是下令重试、最终成功，116 次救回了先前的错放，120 次只是保住了已经正确的结果。** 这是对 Qwen3-VL-8B-Instruct 上层和固定技能组合的事后诊断，不重定义成功。原始严格完成仍为 **422/640**。其中 186 次选择等待、236 次选择重试。不能把后者都归功于修复能力。

## 固定实际选的 B 去向，重试 A 与等长等待相比

每个位置先放 A，第 280 拍上层选择等或重试，第 560 拍再选 B 去向。两种中段都有 280 拍物理推进。按同一复位、首派和用户指令，匹配 [319 的实测分支](../codex-319-rua-tabletop-controls/README.md)，让 B 去向保持为上层**实际选择**，即使它不符合指令。比较的是同一个去向下两个执行结果，并未假设代理看到另一张图也会做同一选择。若实选等待，对照就是它本身。不同于 [361](../codex-361-rua-return-exchange/README.md) 给定指令要求的 B、交换两个首选动作的检验。

| 首放状态 | 实选重试 | 仅重试严格通过 | 都通过 | 仅等待通过 | 都没通过 |
|---|---:|---:|---:|---:|---:|
| 放对 | 129 | 0 | 120 | 9 | 0 |
| 放错 | 180 | 116 | 0 | 0 | 64 |
| 未确认 | 1 | 0 | 0 | 0 | 1 |
| 总计 | 310 | 116 | 120 | 9 | 65 |

- **保住原结果。** 422 次严格成功与 302 次完整运输见证的差集恰好是上述 120 次。它们在第 281–560 拍均未记录到任一夹指与 A 的接触，A 的目标放置谓词逐拍成立，且符合第 560、840 拍的末十拍保持条件。首段与 B 段都有运输见证，119 次末窗排他支撑成立，1 次还缺这项。不能称为 120 次重抓成功，也不能据此断言 A 完全未动。保持任务结果仍有价值。
- **救回错放。** 116 次既有 A 的再搬运和完整见证，又满足同路等待失败；分母是 180 次实际错放重试，不是 [332](../codex-332-rua-tabletop-transfer/README.md) 在指定 B 下可修复的 133 个机会。反过来，9 次重试丢掉了等待本会取得的严格成功。这不是 9 次都确认搬动了 A。
- **失败深度。** 310 次重试中，129 次未确认抓握、56 次只确认抓握、0 次只到抬升、125 次确认搬运。按[原事件定义](../codex-334-crossed-replication/trace334.py)，抓握需连续三拍双指接触；未确认不等于完全未接触。错放重试的 180 次依次为 7、56、0、117；117 次搬运仍有 1 次未通过任务。不能用授权次数代替接触次数。
- **分母。** 四种桌面、44 个有序物体对、160 次复位，每次复位两种首派 × 两个意图。640 个位置中 2 个首问未决，保留在总分母，不填末态；638 条完整路径中，328 次等待、310 次重试。4 个未确认首放也未删除。不是 640 个独立任务，不是未见训练分布或训练原因的证明。

| 桌面 | 位置 | 首问停止 | 严格成功 | 完整运输见证 | 重试 | 原成功保持 | 错放挽回 | 重试损失 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Main | 176 | 1 | 118 | 85 | 86 | 33 | 33 | 3 |
| Kitchen | 176 | 0 | 122 | 89 | 85 | 33 | 35 | 1 |
| Living | 132 | 0 | 77 | 51 | 65 | 26 | 18 | 3 |
| Study | 156 | 1 | 105 | 77 | 74 | 28 | 30 | 2 |
| 总计 | 640 | 2 | 422 | 302 | 310 | 120 | 116 | 9 |

这里的 `strict` 是两个放置谓词在末十拍成立且所有受监控夹指接触均已解除，不是 `strict20`。`witnessed` 另需排他直接支撑和每段指定搬运的见证，要求重试时也要有该段搬运。它是**此固定技能协议**的补充诊断，不是任意策略的通用成功定义。`contact` 和 `uninterrupted` 只看中段的 A；后者只看放置谓词，不是连续无接触。`exclusive` 已含严格成功。`matched` 以等待为基准，`gain/loss` 表示实际动作得/失；未出现的类别计数在 JSON 直方图中省略。

## 一条命令从证据复算 / Reproduce

```sh
python -B -I -S scripts/vla_diag_rua_retry_trace.py
# Inspect two successful retries with the same goal and reset, and a stopped position.
python -B -I -S scripts/vla_diag_rua_retry_trace.py --position 5 7 449
python -B -I -S -m unittest discover -s experiments/shared/codex-365-rua-retry-witness
```

The reader rechecks the full 40-block primary report and exchange control **before** listing any positions. It binds host grants and replay digests to the four physical continuations and checks the actual and matched wait endpoints against a second mask reader. Index 5 recovered a wrong placement; 7 kept an existing success; 449 stopped at tick 280. Import `review(question, row, controls)` only for trusted, independently verified two-bin host records. `summarize` describes its input, not admission to the 640-position panel. Missing or ambiguous execution is not a verified abstention. No new questions, simulations, camera access or services. Python 3.10 and 3.14, standard library. Canonical card SHA-256: `b47130404f8a0fecc1c345ea3f67a64b68d6434f3d764322f18e7406a966d4ab`.
