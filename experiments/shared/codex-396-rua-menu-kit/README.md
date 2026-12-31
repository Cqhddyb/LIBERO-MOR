# 直接测试工具顺序依赖 / Paired visual menu kit

[登记](../2027-01-01-codex-396-rua-menu-kit.md) · [示例 HTML](report.html) · [接入说明](portable.md) · [版本记录](archive.json) · [原顺序](../codex-393-rua-order-selector/README.md) · [反向菜单](../codex-395-rua-menu-crossover/README.md) · [另一个问题：交还后的在线纠偏](../codex-394-rua-visual-return/README.md)

**要测的是：图像与指令都不改，只交换两行工具说明，模型是否改变动作选择？** 32 个合格起点各两条相反指令，每个请求展示两种菜单。示例中的单题正确数只差 1 个，但 61/64 次决定随首项一起翻转，0/32 个起点四格全对。不是 128 个场景，不是机器人执行成绩。

## 一分钟复算

在仓库根目录，用 Python 3.10+。构建输出必须是新文件。两条命令都会从公开的源证据重新生成包，在新的临时目录验证参考答案、HTML 与模拟接入负控。`--verify` 不会解压或运行传入的 ZIP。

```sh
python -B -I -S experiments/shared/codex-396-rua-menu-kit/bundle396.py --build my-menu-kit.zip
python -B -I -S experiments/shared/codex-396-rua-menu-kit/bundle396.py --verify my-menu-kit.zip
```

ZIP：14 项，223,882 字节，SHA-256 `6b44c11a8e07085ae0b4acef7f394886314706f31a9f2e421c06586504f70df8`。核对外层摘要后解压到空目录，在解压目录执行下面的命令。这里的 `--pin` 是规范化题册摘要，**不是** ZIP 摘要。

```sh
python -B -I -S menu.py --pin 61ae3f9dc97613da95a8a556757506f22aa8e75d5ecd0e3daf18c2d6761aafa4 --html card.html example > card.json
```

打开 `card.html`，下方可展开查看全部 64 个配对。`card.questions` 为同一请求跨菜单的四格表，`card.starts` 为两个指令 × 两版菜单的整组判定。此示例复算原有两批模型回执，不启动新模型。

## 测自己的上层

按 [包内说明](portable.md) 先登记身份和承诺，再实现两个回调。`load_frames(i)` 从**可信评测端**提供同一复位的前视和腕视 RGB；每个起点仅载入一次。`exchange(packet,120)` 隔离地调用无历史策略，只传英文提示与两张图，返回 `{"first":"near"}` 或 `{"first":"far"}`。每次使用新私有目录，在可信端调用 `menu.run` 后独立记下封口，最后 `menu.py --pin … --html my-card.html score …`。新版固定交错出题，不向模型提供题号、次序和参考动作。外部运行者必须负责隔离、硬超时、单次登记与保留原始证据，脚本不能认证自签身份。

包内提供公开任务编译器、双视图承诺和评分器。**只有示例与离线算分不依赖仿真**；新的真实策略仍需自行准备 LIBERO 资产与合格 RGB，原始影像与模型不在 ZIP 内。不能生成同一初态时应另登记，不应替换参考图或记零。`order.py` 的两个正控属于 [390 的资格验证](../codex-390-atlas-order-kit/README.md)，不是这里的参赛结果。
