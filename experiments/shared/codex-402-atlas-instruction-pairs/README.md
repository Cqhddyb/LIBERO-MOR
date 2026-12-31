# 一份包，测清楚动谁、对齐谁、谁先动

[接入约定与记录示例](portable.md) · [目录和 ZIP 摘要](archive.json) · [标准库评分器](pairs.py) · [资格来源检查与构建](bundle402.py) · [预登记](../2027-01-01-codex-402-atlas-instruction-pairs.md)

同一物理起点交给策略两次。两次只换用户看到的要求，不换标准观测。**一次做对不代表两条指令都能做对**。同时看两个方向、严格反判、末窗与低影响结果，区分指令执行和固定动作。第三方可以先拿一整对接入，验证后再跑整个清单。包内的四对资格演示没有模型成绩。

| 对照 | 资格来源 | 合格起点 | 请求 | 工作面–三物图 | 语义（本行去重） |
|---|---|---:|---:|---:|---:|
| 移动对象互换 | [367](../codex-367-atlas-depth-alignment/README.md)、[373](../codex-373-atlas-distractor-alignment/README.md) | 107 | 214 | 28 | 12 |
| 参照改变，移动物固定 | [400](../codex-400-atlas-reference-clearance/README.md) | 64 | 128 | 16 | 8 |
| 先后互换，终点不变 | [389](../codex-389-atlas-ordered-alignment/README.md) | 32 | 64 | 8 | 4 |
| **跨来源去重** | **四个既有工作面** | **203** | **406** | **52** | **20** |

为什么不是 24？单次移动有四种重复语义：黄油或布丁分别对齐黑碗或奶油奶酪。改变旁物、种子和起点，或换一种提问角度，都不再增加语义数。16 种单推与 4 种有序双推分别计。52 是工作面与无序物体三元组，不是独立房间，406 也不是 406 个独立任务。367 的 96 组设计只取合格的 91 组；[398 窄通道](../codex-398-atlas-reference-choice/README.md)不合格，不补入任何单侧题。这里没有更改主表分母。

## 从 Git 重建

仓库根目录，Python 3.10+ 标准库，输出路径必须不存在。`--verify` 从已提交原件重建后与传入文件逐字节比对，绝不执行传入 ZIP。归档只含 11 个文件，398,217 字节，SHA-256 `1c971ee0251940ed9b0808fcbf609be060449008877dcd3d270a55bc14e66dfb`。

```sh
python -B -I -S experiments/shared/codex-402-atlas-instruction-pairs/bundle402.py --build atlas-pairs.zip
python -B -I -S experiments/shared/codex-402-atlas-instruction-pairs/bundle402.py --verify atlas-pairs.zip
python -B -I -S experiments/shared/codex-402-atlas-instruction-pairs/test402.py
```

将核实后的 ZIP 解压到空文件夹，在**解压后的文件夹**内运行。下面的 `--pin` 为目录文件散列，不是外层 ZIP 的散列。

```sh
python -B -I -S pairs.py --pin fe6e9fafcca1ad6d26fc50479d8ae3fef2381e950c158e1f945475f093327220 list
python -B -I -S pairs.py --pin fe6e9fafcca1ad6d26fc50479d8ae3fef2381e950c158e1f945475f093327220 example
python -B -I -S pairs.py --pin fe6e9fafcca1ad6d26fc50479d8ae3fef2381e950c158e1f945475f093327220 --pair 400-00 export demo
```

离线清单、规格生成和打分不需要网络、模拟器或权重。实际评测需自行搭建可信的 LIBERO 宿主和策略，按 [接入约定](portable.md) 校验双复位、相机、动作后的逐拍信号、单调墙钟和等待。若两条指令的实际画面不能匹配，不允许悄悄换一组初态。代码和资格信号均可复核，但不从摘要认证外部执行。报告按三种对照分别给分，不混算成总冠军，也不合并不同操作长度的时间预算。
