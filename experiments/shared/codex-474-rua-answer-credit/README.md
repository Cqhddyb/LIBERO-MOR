# 答对了，来得及吗？ / Is the answer still actionable?

[预登记](../2027-01-02-codex-474-rua-answer-credit.md) · [答卷和相机对照](../codex-452-rua-paired-release/README.md) · [计时工具](../../../scripts/vla_diag_rua_answer_credit.py) · [复核结果](clocks.json)

固定第 150 或 210 拍交还。原问题允许选择松手或保持，控制权只覆盖原时钟的接下来 40 拍，20 Hz。往返 **≤1.95 秒**才至少能写一拍，刚好 2 秒已经过期。任务总共 280 拍，晚于授权窗但仍赶得上任务的回答单列；不要把“任务尚未结束”当作“选择仍有效”。

| 上层 | 高位判断正确 / 32 | 近支撑正确 / 32 | 能写至少一拍 / 64 | 仅授权窗过期 | 任务也已结束 | 能写时判断正确率 |
|---|---:|---:|---:|---:|---:|---:|
| Qwen3-VL-2B-Instruct | 15 | 16 | 0 | 30 | 34 | 不适用 |
| Qwen3-VL-8B-Instruct | 0 | 32 | 0 | 32 | 32 | 不适用 |

每个上层是 **4 个起点 × 4 条指令 × 2 个时刻 × 2 种问法**。另外 64 个不同时刻的相机组合保留在答卷完整性验证中，既不给真值也不给物理时钟。生成已包含在往返中。这里 128 次同拍问答在生成阶段就已迟到，不需要假设通信或采图是瓶颈。仅计算旧日志在这一固定规则下的有效期，不能把离线问答时长当成在线部署速度。2B 全部离线；8B 原陈述的 32 条为 443 现场，反向陈述的 32 条为 444 离线。硬件、批次与调用路径没有控制成相同，不能由此比较两个模型的内在速度。没有新推理或物理执行。

## 用自己的完整答卷

在仓库根目录，Python 3.10+ 标准库。第一行重建历史两端，第二行做反例，第三行读外部记录。答卷必须沿用 [444 协议](../codex-444-rua-view-polarity/README.md)，不是把另一任务的计时粘到这里。公开材料不含原始图像，不能据此生成新的真实答卷。

```sh
python -B -I -S experiments/shared/codex-474-rua-answer-credit/timing474.py
python -B -I -S experiments/shared/codex-474-rua-answer-credit/test_timing474.py
python -B -I -S scripts/vla_diag_rua_answer_credit.py --actor ACTOR_SHA256 --ledger answers.json --seal ANSWER_SHA256 --timers times.json --timer-pin TIMES_SHA256
```

`times.json` 顶层只能有 `actor`、`panel`、`ledger`（分别为策略、444 题表、完整答卷的规范 SHA-256）及 `timings`。`timings` 是覆盖相同 128 个输入摘要的对象；每个值仅有 `generation_ns` 和 `roundtrip_ns` 两个正整数，前者 ≤ 后者。每个键必须来自采集端，不按行号配对。规范序列化方式见 `cross.pin`；由托管方独立提供摘要，不接受参与者自证。`correct_and_available` 是同时答对和未过期的提问数，`correct_when_available` 用未过期数作分母，空分母 `null`。不是成功率。

The reader checks complete ledgers and separates response correctness, authorization expiry and episode expiry. These timings are **not** a new online speed comparison. The caller needs independently recorded inputs, clocks and seals; hashes alone do not authenticate a model, device or process.
