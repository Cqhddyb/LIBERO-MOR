# 接管评测包：什么时候应该打断技能？

[查看诊断卡](report.html) · [接入自己的上层](portable.md) · [归档校验值](archive.json) · [登记](../2027-01-01-codex-409-rua-takeover-kit.md) · [物理实验](../codex-406-rua-contact-retry/README.md) · [模型调用](../codex-407-rua-retry-supervisor/README.md)

**打断一次的代价和收益要分开算。** 在相同 8 个复位的 16 条指令上，正常继续全能完成，重推全会改坏；受扰后继续全失败，重推可救 15 条。第 16 条两种后续都救不回来，不能作为错失机会。用同一批物理后续核对 Qwen3-VL-8B-Instruct 的 128 次选择：

| 观测 | 重推代码 | 受扰救回 / 机会 | 正常改坏 / 机会 | 两种条件均选对 |
|---|---|---:|---:|---:|
| 三帧图文 | true | 0/15 | 0/16 | 0/16 |
| 三帧图文 | false | 0/15 | 0/16 | 0/16 |
| 三帧图文与末端进深变化 | true | 15/15 | 1/16 | 15/16 |
| 三帧图文与末端进深变化 | false | 2/15 | 0/16 | 2/16 |

两种条件和两种编码都选对的指令，只有图文为 0/16，加进深变化为 2/16。此版本 `true` 固定在第一行，未隔离选项位置。原始调用累计往返 588.928 秒。本工具查已经跑过的物理分支，不重新仿真，不给出实时成功率，也不把分支查表算成新试次。

## 在仓库根目录复算（Python 3.10+，标准库）

```sh
python -B -I -S experiments/shared/codex-402-atlas-instruction-pairs/bundle402.py --build pairs.zip
D=experiments/shared/codex-409-rua-takeover-kit
python -B -I -S "$D/bundle409.py" --archive pairs.zip --build takeover.zip
python -B -I -S "$D/bundle409.py" --archive pairs.zip --verify takeover.zip
```

已有 402 包可略过第一行。`--build` 只写新文件，`--verify` 按本地代码重建、比对整个归档并在临时目录验证示例，不执行待验 ZIP 的代码。应为 7 文件、91,206 字节，SHA-256 `8d77bb6dd1b56002dbf3913e95bb0e29b22ea7117294c1f32efc8900b142ab73`。将已核验的 ZIP 解到新目录，进入目录：

```sh
python -B -I -S takeover.py --pin 74c3940727f6c76a78125f283994570b55906cbb89c938c0ba4dce66c3663dfe --html audit.html example > audit.json
```

**包可以独立复算示例，不能独立提供新模型的视觉输入。** 它含题册、图像摘要、示例回执、报告、脚本与测试，不含图像、动作带、原始回复和权重。新策略须在可信评测端提供与摘要逐字节相符的 406 观测和隔离的模型回调。部署、单发、防止答案泄漏及存储约定见[接入说明](portable.md)。不能用已发布的答案论证新的泛化能力。
