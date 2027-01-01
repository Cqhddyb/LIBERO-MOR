# 427 · 给自己的控制策略生成一份可复算的诊断卡

[离线页面](example/index.html) · [逐题明细](example/requests.csv) · [机器可读卡](example/card.json) · [命令行程序](../../../scripts/vla_diag_rua_report.py) · [登记与检查](../2027-01-01-codex-427-rua-user-report.md)

先在仓库根目录运行。Python 3.10+，只用标准库，**不执行策略、不联网、不装仿真器**。打开 `my-example/index.html`，无需服务器。

```sh
python -B -I -S scripts/vla_diag_rua_report.py --example --out my-example
python -B -I -S scripts/vla_diag_rua_report.py --example --verify my-example
```

改为[自己的原生收据](../../../docs/vla_diag_rua_start.md)。`PLAN` 和 `EVIDENCE` 换成文件，`PIN` 和 `SEAL` 换成另行保存的摘要。可以只交一批，也可以重复 `--batch`。给出的顺序是批号顺序，复核时要一致。`--pairs-zip` 可复用已核对的 402 题册，`contacts` 不接受它。

```sh
python -B -I -S scripts/vla_diag_rua_report.py --batch PLAN PIN EVIDENCE SEAL --batch PLAN2 PIN2 EVIDENCE2 SEAL2 --out my-report
python -B -I -S scripts/vla_diag_rua_report.py --batch PLAN PIN EVIDENCE SEAL --batch PLAN2 PIN2 EVIDENCE2 SEAL2 --verify my-report
```

- 新目录必须不存在；核验**从原件重建**三个文件，再比较精确字节，额外文件、改动、缺文件都拒绝。程序核验原有回放收据，而非重新执行回放。报告不包含动作、图片、模型输出、设备名或原件路径。分享前仍请检查任务与成绩是否可公开。
- 一份报告只能有一个面板、同一个策略承诺（上下层、配置与块长），各批起点互斥。每批必须完整并通过原生读者。不能用零分代替中断，不能合并两种宽松标准。无法从材料知道提交者是否藏了整个批次，亦不能认证模型身份。请同时保存事前计划及原始摘要。

## 怎么读示例？

[413](../codex-413-rua-live-takeover/README.md) 的受阻条件，两批、8 起点、每起点两种要求。Qwen3-VL-8B-Instruct 每局只做一次受限进度判断，并非独立完成全程规划。以下是原件复算，**零新增模型调用、零新增物理局**。

| 问题 | 读数 | 不能据此推断 |
|---|---|---|
| 只看终点会怎样？ | 名义 16/16，严格与低影响均 15/16；`400-53` 侧 0 在整组中都未严格出现 | 重新分配指令必然能救回 |
| 换一句要求还行吗？ | 至少一侧严格成功 8/8，两侧全过 7/8 | 覆盖全部语义；只测了 4/20 种、1 个工作面 |
| 委托后真有接手吗？ | 128 次交还，16 次下一块直写，112 次再委托，0 次用完预算 | 交还次数或切换次数就是救回次数 |
| 摄像是否重复计入？ | 704 次读，448 次实采，256 次同拍复用 | 命中比例就是加速比 |
| 整局快是否代表每次响应都快？ | 14/16 局墙钟 ≤ 模拟，但 16/16 局第 9 块等待超过 1 秒。最长 7.282 秒 | 锁步等待就是物理丢拍或实时成功率 |

`goal` 以**要求**为分母：`strict` 本题严格达到、`other_only` 仅在同组其他轨迹中达到、`absent` 整组未出现。`completed` 以**轨迹**为单位记其达到的侧号，未达到任何侧则留空。`nominal20` 为末 20 拍谓词。`relaxed` 包含严格成功：推移用 `low_impact`，触碰用 `inclusive`。仅改语言的同终点组使用 `identical_except_instruction`；未测时成绩为 `null`。

墙钟 = 上层阻塞 + 技能阻塞 + 相机服务 + 其余局内时间。上层已包括模型往返；外部通用收据不能单独识别它，故 `measured_model_ns` 为空而非零。模拟钟按实写拍数 × 50 ms，长等待只看工作端往返是否大于整块模拟时长。块号从 1 开始，侧号从 0 开始。逐块界限详见 [424](../codex-424-rua-block-wait/README.md)，组内重判见 [419](../codex-419-rua-cross-judgment/README.md)，语义覆盖见 [425](../codex-425-atlas-process-coverage/README.md)。
