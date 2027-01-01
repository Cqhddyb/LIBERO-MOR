# 区域终态通过，具体哪一步还没完成？

[接入规则](../../../docs/vla_diag_rua_start.md) · [过程卡代码](../../../scripts/vla_diag_rua_lift_progress.py) · [登记](../2027-01-02-codex-471-rua-lift-progress.md) · [原始判据](../codex-438-atlas-lift-return/README.md) · [九组复核](summary.json)

**提举再归位的任务中，把东西留在原处就可能通过区域检查。** 标准 `lift` 提交走原 `score` 命令即可，不增发请求。控制报告仍在 `--out`，原 SHA-256 不变。省略 `--text` 可在标准输出的 `progress` 取得逐题记录和汇总，`progress_sha256` 单独承诺该部分，`source_report` 指向原报告。只读，无需模型、模拟器、NumPy 或 GPU。

```sh
python -B -I -S scripts/vla_diag_rua.py example lift --text
python -B -I -S scripts/vla_diag_rua.py score --plan plan.json --pin PLAN_SHA256 \
  --evidence evidence.json.gz --seal EVIDENCE_SHA256 --out new-native-report.json
python -B -I -S experiments/shared/codex-471-rua-lift-progress/audit471.py
python -B -I -S experiments/shared/codex-471-rua-lift-progress/test471.py
```

`score` 的计划与封条由评测方独立提供。不要直接给内部投影函数传参与者自报的分数。`audit471.py` 重判 [439](../codex-439-rua-loaded-handback/README.md)、[441](../codex-441-rua-grip-fallback/README.md)、[443](../codex-443-rua-visual-release/README.md) 已公开的逐拍信号与回放承诺，不重做模型调用或物理，也不把 84 份记录当作 84 个独立场景。核验摘要 `6adb6ab4537c610e3f78e732e6861a726fa17426abeee7115a42b11c77231e7a`。

## 读卡

- `conditional`：抓目标（双指连续三拍；首次确认记第 3 拍，而非起始拍）→ 在要求高度夹持满一秒 → 同一段夹持中降回 → 首次出现合格的归位窗口 → 最后窗口仍合格 → 宽松通过 → 严格通过。每一关的分母是上一关通过数，没有机会时为 `null` / `n/a`。**正式严格和宽松成功率始终以原始全部请求为分母**，不被条件通过率替代。
- `first_missing`：按上述必要条件的首项缺失归入唯一一格，全部满足记 `passed`。最后两关检查全程规则，不是时间点。`first_confirmation` 为前四个里程碑的首次确认时刻，可以来自不同尝试，并非同一次夹持的分段时长。`flags` 可重叠，不能相加。`other_grip_only` 指没夹住目标、夹住另一个候选物，不含第三件被动陪物。`high_unheld` 指目标高于原位 10 mm 时未被双指夹持，不要求之前已经带载。
- `nominal` 单独统计最后 20 拍三物都在原区的请求，列出这些请求的首项缺失、风险标记，以及与严格和宽松的完整交叉表。`process_only` 也保留，不假设两套规则互相蕴含。控制权如何切换、带载后哪一拍失持，仍查原 `windows`。

## 旧收据揭示了哪些不同的失败？

| 组别 | 三物末窗在区 | 严格 | 首个未过条件（仅列失败） |
|---|---:|---:|---|
| 439 直控、委托、故障三路（各自） | 各 4/4 | 各 0/4 | 各 4 次没夹住目标 |
| 441 保持 | 4/4 | 4/4 | 无 |
| 441 打开 | 2/4 | 0/4 | 1 次未持满，3 次未同段降回 |
| 443 第 150 拍交还，8B 现场选择 | 14/16 | 0/16 | 2 次未持满，14 次未同段降回 |
| 同上，反动作 | 16/16 | 16/16 | 无 |
| 443 第 210 拍交还，8B 现场选择 | 16/16 | 16/16 | 无 |
| 同上，反动作 | 16/16 | 0/16 | 2 次未形成归位窗，14 次通过末窗但未过宽松全程规则 |

443 在第 150 拍和第 210 拍分别有 **14/16、16/16** 对满足“两支都通过区域末窗，但只有一支严格完成”。在两组中，胜出的支路恰好相反。配对按同一起点和指令，不按顺序碰巧对齐。反动作是已执行的配对控制，不是另一个模型的回答。结论仅适用于这些示教技能和指定接手时刻；不能据此推断模型的训练数据、架构缺陷或自由规划水平。
