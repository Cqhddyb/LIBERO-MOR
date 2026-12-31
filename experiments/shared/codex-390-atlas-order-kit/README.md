# Test execution order without changing the goal / 双物顺序任务包

[实验登记](../2027-01-01-codex-390-atlas-order-kit.md) · [物理资格](../codex-389-atlas-ordered-alignment/README.md) · [64 条请求与事件时刻](qualification.csv) · [独立摘要](archive.json) · [接入约定](portable.md) · [交还后的物理对照](../codex-392-rua-delivery-card/README.md)

**用例。** 只改变谁先动，既不变更起点也不调整终点。对同一轨迹只交换裁判指令，64/64 仍过终点末窗、0/64 通过过程要求。用此包给外部模型导出每个起点的两条原生 BDDL，再把实际执行后受信任的逐拍记录交给评分器。报告区分终点齐平、末窗放手、第一件失守、过早动第二件、低影响、严格通过、双向覆盖、真实等待与模拟时间差。**本次公开的是 32 个物理起点的资格证据，不是参赛模型成绩。**

## 生成与校验 ZIP

在仓库根目录，Python 3.10+，仅用标准库。生成到不存在的新文件；已有 ZIP 使用 `--verify`，不执行外部 ZIP 内容。构建与校验都从已封材料在空目录重新生成、自检、对齐清单与摘要。

```sh
D=experiments/shared/codex-390-atlas-order-kit
python -B -I -S "$D/bundle390.py" --build atlas-ordered-alignment-390.zip
python -B -I -S "$D/bundle390.py" --verify atlas-ordered-alignment-390.zip
python -B -I -S "$D/crosscheck390.py"
```

八个文件，122,888 字节，ZIP SHA-256 `ba14c4e9e04417616ffc7f289d7f440eff1df4f977aea8c48ac19ffc8dcdd76e`。文件名不参与外层散列。独立复核脚本不导入原评分器，核对原序和反序、负控、交还后 20 条及全分辨率曲线；它在仓库内运行，不是 ZIP 的依赖。

## 解压后，从示例开始

先校验 ZIP 摘要，再在空目录解压运行。`--pin` 为独立发布的**名录**摘要而非 ZIP 摘要。命令不依赖完整仓库或 GPU。只导出模拟环境输入、绑定和纯文本指令，不附模拟器、图片、原始动作或权重。`example` 的两个正控来自起点 0，各有相反顺序重判字段；不要把重判作为独立模型记录。

```sh
PIN=cdc13c0410b812ba58f82246ecc89308be07f108a93f6cef9312180b0c8415b8
python -B -I -S order.py --pin "$PIN" list
python -B -I -S order.py --pin "$PIN" example
python -B -I -S order.py --pin "$PIN" export 0 0 task-ab
python -B -I -S order.py --pin "$PIN" export 0 1 task-ba
```

`judge` 接一局，`panel` 要求同一冻结身份、完整 64 条记录，拒绝重复、超时、绑定错误和不完整面板。主办端须独立核对记录来源；不能从外部自签账本推定物理可信，也不混入原 Core、Pace 或已封任务。若显示设备无法复现参考首帧，应另立版本登记，不能把不一致填成命中。
