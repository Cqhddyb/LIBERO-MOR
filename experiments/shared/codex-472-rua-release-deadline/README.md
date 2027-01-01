# 交还时，还有时间执行回答吗？ / Does the answer still matter?

[预登记](../2027-01-02-codex-472-rua-release-deadline.md) · [原始视觉判断](../codex-443-rua-visual-release/README.md) · [严格与宽松判据](../codex-438-atlas-lift-return/README.md) · [预算清单](plan.json) · [逐对结果](summary.json) · [时间分解](clocks.json)

在 20 Hz、280 拍的提举归位任务上，模型选择松手，宿主执行反动作保持。**能否收到回答、动作是否不同、物理是否不同、能否改变任务成败，是四个不同的问题。** 同一对分支计入同一次往返耗时。每组 4 个起点 × 4 条指令，重复测量，不是 96 个独立场景。

| 交还时刻 | 等待 | 答复后余拍 | 可下发 / 16 | 物理有别 / 16 | 严格通过：松手 / 保持（各 16） | 能以严格结果区分的对数 |
|---|---|---:|---:|---:|---:|---:|
| 150，高位 | 停表 | 130 | 16 | 16 | 0 / 16 | 16 |
| 150 | 原往返的 1/4 | 101–111 | 16 | 16 | 0 / 0 | 0 |
| 150 | 原往返 | 17–56 | 16 | 16 | 0 / 0 | 0 |
| 210，近支撑 | 停表 | 70 | 16 | 16 | 16 / 0 | 16 |
| 210 | 原往返的 1/4 | 45–51 | 16 | 16 | 0 / 0 | 0 |
| 210 | 原往返 | 0 | 0 | 0 | 0 / 0 | 0 |

- 高位全额等待：松手 16/16 出现高处失持，保持 0/16，但保持也没有在同段夹持内降回。只扣 1/4 时保持全部完成降回，却没有形成合格的连续归位窗。不能根据两边都失败断言动作无影响。
- 近支撑全额等待：原往返需 75–97 拍，剩下 70 拍内未下发任何回复动作。两列引用**同一条**实写，区域末窗全过，但都没有合格归位窗。行级 `strict_pair=not_applied`，不进已下发的 `neither`。1/4 下两支都能下发且全部降回，仍未形成合格归位窗。两档等待下严格与宽松均无通过。
- 严格成功率分母始终是全组。只有一支严格通过才比较选择正确与否，`selected_on_opportunities.rate` 在零机会时为 `null`，不是 0%。`eligible_split` 则是在有下发机会的对里有多少能区分。

## 只读复算 / Regrade without a GPU

从仓库根目录，Python 3.10+ 标准库。第一条可去掉 `--text` 获得 JSON，用 `--out NEW_FILE` 保存；第二条另核对已发布汇总。公开复算验证冻结的 64 条原件、[脱敏干预信号及回放承诺](treatments.json.gz)，不重新仿真，不包含私有动作或图像。

```sh
python -B -I -S scripts/vla_diag_rua.py example release-deadline --text
python -B -I -S experiments/shared/codex-472-rua-release-deadline/reader472.py
python -B -I -S -m unittest discover -s experiments/shared/codex-472-rua-release-deadline -p 'test*472.py'
```

Only the original single visual decision at each handoff came from Qwen3-VL-8B-Instruct. The skill is a fixed demonstration. No online replanning or added inference. Both branches wait for the same measured exchange, rounded up to whole 50 ms ticks. During the wait, the first six channels are zero and the last gripper command is preserved bitwise. The original suffix then runs until the unchanged deadline. Quarter time is a sensitivity check, **not** a measured speedup. The 128 logical interventions reduce to 112 distinct physical executions and 112 independent replays. Do not rank agents by this counterfactual or transfer these latencies to another machine.

## 用自己的计时和实收记录 / Bring your own receipts

[时间工具](../../../scripts/vla_diag_rua_reply_margin.py)：`timings.json` 为非空数组，每局恰好一次决策，字段依次为 `model_ns`, `roundtrip_ns`, `callback_ns`, `policy_wait_ns`, `wall_ns`，均为正整数、从内到外嵌套。仅按首次超过预留预算的层归类，不把生成、往返、回调三次相加，也不能由差值指认相机或通信开销。留 1、40、60 拍仅为余量检查，不是三个通过条件。

[动作工具](../../../scripts/vla_diag_rua_release_deadline.py)：两份原始动作与两份独立实收，均为无头、逐行小端 float32 `[T,7]`，前缀共同、原后缀不同。示例纳秒数仅说明格式。省略 `--received` 只预览，不能证明实收；可选 `lockstep`、`quarter`、`full`。审计动作字节不替代物理裁判。

```sh
python -B -I -S scripts/vla_diag_rua_reply_margin.py timings.json --ticks 280 --handoff 210 --reserve 1 40 60
python -B -I -S scripts/vla_diag_rua_release_deadline.py left.bin right.bin --handoff 210 --roundtrip-ns 3600000000 --mode full --received received-left.bin received-right.bin
```
