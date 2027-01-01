# 429 · 每条指令到底差在哪一项？

[已生成的中文诊断卡](example/index.html) · [逐题表](example/requests.csv) · [JSON](example/card.json) · [多来源核对](inspection.json) · [判据实现](../../../scripts/vla_diag_rua_criteria.py) · [登记与结果](../2027-01-01-codex-429-rua-criterion-breakdown.md)

这是 [427 用户报告](../codex-427-rua-user-report/README.md) 的可选 `--explain` 模式。接入者只需保留自己的完整原生收据，无需保存特权图像、修改策略或训练另一个评判模型。Python 3.10+ 标准库，仓库根目录运行：

```sh
python -B -I -S scripts/vla_diag_rua_report.py --example --explain --out example-explained
python -B -I -S scripts/vla_diag_rua_report.py --example --explain --verify example-explained
python -B -I -S scripts/vla_diag_rua_report.py --batch PLAN PIN EVIDENCE SEAL --explain --out my-report
python -B -I -S scripts/vla_diag_rua_report.py --batch PLAN PIN EVIDENCE SEAL --explain --verify my-report
```

前两行展示并核验 [413 受阻 8B 上层](../codex-413-rua-live-takeover/README.md)的两批记录：一局一次受限决策。16 条名义都通过，严格 15 条；只有 `400-53` 侧 0 的末窗相对深度与初始位置要求不满足，净推进、末窗无接触与持续支撑均满足。两项未满足属于**同一条**，不能算成两个失败。`--example` 预期摘要 `8fdb7fed6631d44d53b75bec78805994e3ae626de38e02ad3ec4e7bbce17ebd2`。

后两行换成自己的 `pairs` 或 `contacts` 计划、另存摘要与证据。可重复 `--batch` 提交同策略、同协议且起点互斥的完整批次；复核时保留相同顺序和 `--explain`。HTML 汇总各轴未过数和适用分母、按题列出未过组合；CSV 提供 `failed_checks`、`not_applicable`；JSON `rows[].criteria` 使用 `true / false / null`，`criterion_breakdown` 列明判据和组合。无此选项仍生成原版，不改变任何得分。主裁判始终是原生物理验证器；新读者与之不一致即拒绝。只验收据，不重新回放或推理，不认证模型身份。

## 三个工作面都是零分，下一步该查什么？

用同一套程序读 [404](../codex-404-rua-crossed-reference-parity/README.md) 与 [417](../codex-417-rua-surface-transfer/README.md) 的已封 Hybrid 学习控制器。下表除了严格成功以外都是**未达到要求的条数**。按工作面分别统计，不跨条件相加。拟合面 `study` 的测试配对未用于拟合；另外三个工作面各有一半配对在原拟合面见过。

| 工作面 | 严格成功 | 末窗相对进深未对齐 | 接触净推进不足 | 高度、倾斜或保护物漂移越界 | 末窗原支撑不连续 | 末窗仍有接触 |
|---|---:|---:|---:|---:|---:|---:|
| study | 16/16 | 0 | 0 | 0 | 0 | 0 |
| main | 0/32 | 32 | 26 | 16 | 0 | 0 |
| kitchen | 0/32 | 32 | 20 | 16 | 0 | 0 |
| living | 0/32 | 32 | 2 | 0 | 0 | 0 |

在 `living`，30 条已经有足够的方向性接触净推进，且没有触发运动安全限制，但仍没有保持位置；`main` 的 26 条连该推进门槛都未达到。净推进按末端接触移动物的那些拍、沿要求方向累计有符号位移，门槛仅 1 mm；它**不等于方向选择正确、接触次数或完成对齐**。三处都不宜先归因为末窗撤手。工作面同时影响布局、成像和初态，不能据此确定模型架构、视觉或训练数据是单一原因。另见 [426](../codex-426-rua-measured-wait-intervention/README.md)，相同的严格失败也可能伴随已对齐却未持续撤手的轨迹。

## 判据的分母

- `mover / reference / order`：`depth20` 逐拍看移动物与**实际参照**的进深差；`position20` 看相对**起始参照**的进深和初始横向位置。两者均需末 20 拍每拍 ≤20 mm。`support20` 是末窗三物持续原支撑，`clear20` 为末窗无机器人接触，`push`、`safe_motion`、`no_other` 按全程计算。双次序同时检查两个移动物，并使用原事件时刻记录检查 `order` 两步按序完成、`preserved` 第一项完成后未被破坏。第一项从未稳定时 `preserved` 不适用，不称为“保持成功”。
- `count`：`count` 是指定物接触段数，间隔至少 20 个完整无目标接触拍才另起段；`pad3` 要求每段有连续 3 拍指定指端接触，零段时不适用。`stable / supported / separate / no_other` 逐项看位姿、原支撑、物间接触和旁触。`high20 / clear20` 检查末窗净空与撤手。412 固定传输负控名义 4/4，实际四条均缺接触次数；不拿零段凑四次指端时长失败。403 双题负控也单列，均不是模型分数。

```sh
python -B -I -S experiments/shared/codex-429-rua-criterion-breakdown/test429.py
python -B -I -S experiments/shared/codex-429-rua-criterion-breakdown/read429.py
```

核收器用 [419](../codex-419-rua-cross-judgment/README.md) 的原始身份和分批摘要，重新核 403、412、404、417；期望 `db9dd35933bbbea50417844c55a2e4cd2ee5391b57d69507cbca812bba001f3d`。顺序与逆向角色等边界另有人造测试，不冒充真实试次。
