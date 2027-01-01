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

## 当成功率相同，回答有用吗？ / Credit relative to silence

`python -B -I -S scripts/vla_diag_rua.py example answer-credit --text` 复核[整卡](credit.json)。这是一项**探索性离线查表**：利用[已执行的原选与反选](../codex-443-rua-visual-release/README.md)和[无回答对照及授权窗](../codex-473-rua-expiring-authority/README.md)。没有让 2B 再控制机器人，也没有把重复问法计作独立轨迹。所有格子仅查对应的同起点、同指令、同交还时刻、同后备、同有效拍数。对照不是“完全不动”：小脑继续原六轴动作，上层沉默，夹爪按预定的本地规则执行。

**一个容易漏掉的现象：** 停表、等待时保持交还前的夹爪命令，8B 和沉默都是 32/64。原答卷却救回了 32 格、损害了另外 32 格。2B 和 8B 只相差一个通过格，逐题有 31 格结果不同。只有报告同一题的变化，才能区分“完全没有贡献”和“对不同问题有方向相反的作用”。

| 后备夹爪 | 时钟 | 沉默严格通过 | 2B 通过（救回，损害） | 8B 通过（救回，损害） | 两者结果不同 |
|---|---|---:|---:|---:|---:|
| 保持上一拍 | 停表 | 32 | 31（16，17） | 32（32，32） | 31 |
| 保持上一拍 | 共同参考的 1/4 | 32 | 15（0，17） | 0（0，32） | 15 |
| 保持上一拍 | 各自历史往返 | 32 | 32（0，0） | 32（0，0） | 0 |
| 示教时间表 | 停表 | 64 | 31（0，33） | 32（0，32） | 31 |
| 示教时间表 | 共同参考的 1/4 | 64 | 47（0，17） | 32（0，32） | 15 |
| 示教时间表 | 各自历史往返 | 64 | 64（0，0） | 64（0，0） | 0 |

每行是同一批 **64 个问法格，来自 32 个决策点、16 条指令、4 个起点**。对每个决策点，两模型和两种措辞的共同参考用同一次 443 往返除以 4，不是分别加速模型。在这项假设里，只有高位 32 格的两个回答选项会导致不同的严格结果，2B、8B 分别选中 15、0 格。两者在两种后备下均未使任何一条指令的两个时刻、两种措辞全部通过。各自历史往返下，所有回复都已过期：示教后备取得 16/16 指令四格全过，不是模型都答对。不能由此得出规模、算力、网络、训练覆盖或架构的因果结论。

### 给自己的答卷查表

```sh
python -B -I -S experiments/shared/codex-474-rua-answer-credit/lookup474.py score --actor ACTOR_SHA256 --ledger answers.json --seal ANSWER_SHA256 --timers times.json --timer-pin TIMES_SHA256 --text
```

键和摘要同上。省略 `--text` 获得每组的 `total`、按时刻和原反句划分的 `strata`，以及两问法同过、同题四格全过、同起点全过的计数。`strict = silent + rescues - harms`，`chosen_on_splits` 分母只含松手和保持恰好一边严格通过的格子。`recorded` 只有已过期（于是必为沉默实写）或精确命中该点已有有效拍数时才有后果可查。若新答卷的等待落在未执行过的位置，受影响的组报告 `missing`，整组通过数和条件成绩为 `null`。不会拿一条邻近动作替代，也不会只报有利的子集。

No-reply means the local fallback, not an idle robot. The common quarter-time lookup is a sensitivity analysis, not either model's measured speedup. A timing change without an exact physical match gets no aggregate outcome. No new rollout, independent scene, hardware comparison or guaranteed causal explanation is implied.
