# 016 · 哪种反馈帮助重抓，如何给放置任务计分

[预登记与结果](../2026-12-17-codex-016-feedback-scores.md) · [分组结果](diagnostic/summary.csv) · [逐轨迹数据](diagnostic/conditions.csv) · [配对得失](diagnostic/effects.csv) · [交互](diagnostic/interaction.csv) · [篮子运动](diagnostic/motion.csv)

## 一次替换了什么

以物体已经被夹起为起点。正常分支 A 自主执行。其余分支在前 8 步只把**实际发送给环境**的夹爪命令改成张开。动作队列耗尽之后，模型要为下一段运动读取新观测。我们只在这一次策略调用中改变它看到的内容，之后每条轨迹都用自己的实时输入。这里的“自身反馈”指机器人刚刚执行过动作的那条仿真轨迹产生的传感读数。“正常路径”来自同一格的 A，物理世界和控制器仍沿原来的受扰轨迹运行。模型接收原指令和传感器输入，实验者掌握的接触、入篮和脱手标签只用于评价。

| 第一次重规划所见 | 本体来自自身 | 本体来自正常路径 |
| --- | --- | --- |
| 图像来自自身 | B | D |
| 图像来自正常路径 | E | C |

图像包括外部和腕部两路 RGB。本体包括末端位置、四元数、两指关节位置。D/E 提供跨模态可能矛盾的输入，因而对比衡量在给定另一组读数时切换反馈来源的效果。单次混合的结果不能分辨策略在真实世界更信任哪种传感器。

- `dev` 为源任务 0 初态 0。`diagnostic` 用源任务 3–6 各 3 个初态、两种布局与两条目标指令。每个模型 48 个条件，每个条件对应 A/B/C/D/E 五路。格名中的 A/B 描述目标，独立于分支名。任务 7–9 保留。
- 第 110 步在相同的抬升状态接管，重置一次，种子为 `60100 + 100 × 任务号 + 初态号`。每条 20 Hz 连续 235 步，11.75 秒。SmolVLA 和 OpenVLA-OFT 第一次重规划分别在 H=10、8 步后。按模型内配对。四格和同任务初态有关联，结果按条件计数。
- `mix16.py` 再执行 A/B/C 至 H+8，与 [015](../codex-015/README.md) 的原动作、观测摘要、短窗事件和物理前缀校对，复用 015 这些分支的完整轨迹。D/E 为本轮新增，验证与 B 相同的动作前缀和物理前缀，分别核对实际交给模型的五路读数。`replay16.py` 关闭图像，从初态重放五条完整轨迹，核验动作、命令、状态、事件摘要。`audit.txt` 每行对应一个模型条件和组文件的 SHA-256。`audit.jsonl` 包含两轮文件摘要及各分支的接触、运动读数。

## 严格和宽松如何一起使用

这里的两档判据属于本项目放置实验。两档均要求接管后第 226–235 步目标持续满足入篮谓词。严格档要求这十步的手指接触记录全空。宽松档允许在这十步碰到预先指定的 `basket_1`。同时碰目标、其他物体或非指定容器都会失分。前 225 步中即使有接触也不会自动判失败。始终分开报告目标保持、严格成功、宽松成功和仅宽松成功。各项满足 `strict ≤ relaxed ≤ inside` 以及 `relaxed_only = relaxed − strict`。

[通用函数](release_scores.py)接收末窗的逐步谓词与手指接触映射。类比其他放置任务时，可按实例名传入指定的托盘或容器，默认允许集合为空。缺失观测拒绝计分。手指掩码使用 1、2、3 表示左、右、双指。以下示例最后一步只碰到指定的篮子。

```python
from release_scores import release_scores

result = release_scores([True] * 10, [{}] * 9 + [{'basket_1': 2}],
                        target='milk_1', allowed_receivers={'basket_1'})
assert result['relaxed_only'] and not result['strict']
```

**物理量单列。** 每个完整轨迹的 `contacts` 字符串长 235。每步 1 表示碰目标、2 碰篮子、4 碰其余受监测物体，组合为位或。`masks` 保留最后十步的逐对象原始手指掩码。接触仅由 [Fingers](../codex-004/oracle.py#L44-L64) 的几何体和场景对象字典定义。未测所有机械臂部件和接触力。`whole` 为篮子刚体相对接管时的最大三维位移和最大转角，`last10` 相对第 225 步。位移单位 mm，角度单位度。两个最大值可出现在不同步。位移超过 10 mm 或转角超过 5° 时标记复查，另报 5 mm / 2°、20 mm / 10°，均不参与判分。物体落入篮子、机械臂接触等都可能让篮子运动，不据此认定移动原因或安全性。

## 表格字段

- `conditions.csv` 每行一条轨迹。`*_first` 从 H 后第一步起计，空白表示未达到。放置首达记录完成连续十步时的步号。`outside_later` 指首次宽松达标以后有任一步不满足入篮谓词，未达标留空。`*_steps` 为整个接管期的接触步数，`*_last10` 为末窗接触步数。同一步允许多类接触。`next8` 为首次重规划后八步动作摘要。
- `summary.csv` 的 `*_first_n` 为曾达轨迹数，`*_steps_n` 与 `*_last10_n` 是对应时段至少接触一次的轨迹数。`touch`、`regrasp`、`relift` 从 H 后统计，沿用 015 的事件定义，重抓要求先连续三步无目标接触再有至少连续三步双指接触。无目标接触可在前 H 步开始。`confirmed` 指 013 的第八步已连续三步无目标接触且相对分叉点下降至少 50 mm，`unresolved` 为其余条件。A 以受扰前缀对应格分层。`task_i` 仅取任务 i，`omit_i` 去掉任务 i。
- `effects.csv` 的 `pair` 从右向左切换输入。`gain` 为仅左侧达成，`loss` 为仅右侧达成。`net_pp` 为得失之差除以该行全部配对数再乘 100。`changed_next8` 统计八步命令数组逐位比较不完全相同的格数。`interaction.csv` 报告两种本体条件下视觉差值的差，即 `(B−E)−(D−C)`。`motion.csv` 将严格成功、仅宽松成功和全体分开统计，两个时段的复查数各自独立。

## 公开复算

在仓库根目录运行 Python 3.10+，使用标准库并启用断言。主计分使用接触类别位，`verify16.py` 使用末十步原始实例名独立打分，再按滑动切片检查事件，并复核汇总、配对和运动量统计。公开数据支持复核运动摘要的统计，原始篮子位姿与连续动作需要仿真回放才能重建。

```sh
d=experiments/shared/codex-016
python -B "$d/test16.py" -v
for stage in dev diagnostic; do
  python -B "$d/score16.py" "$stage"
  python -B "$d/verify16.py" "$stage"
done
```

## 仿真复跑

在独立实验目录按 [015 的仿真说明](../codex-015/README.md#仿真复跑) 准备 `phase11` 至 `phase15` 的数据、模型解释器与 EGL 配置，`root` 指向这些目录的共同父目录。以下 Bash 命令运行开发组。正式组将 `stage` 设为 `diagnostic`，`pairs` 设为 `({3..6}:{0..2})`。完整组在动作归档写入后原子保存 JSON。重新调度会跳过已有组，复核时仍需覆盖全部条件。

```bash
set -euo pipefail
s=experiments/shared
d="$s/codex-016"
stage=dev
pairs=(0:0)
out="$root/phase16/$stage"
mkdir -p "$out"
for model in smol oft; do
  py="$PY_SMOL"
  if [ "$model" = oft ]; then py="$PY_INTACT"; fi
  "$py" "$d/mix16.py" "$model" "$out" "$s/codex-004/phase4-reference.npz" "$root" "${pairs[@]}"
done
for pair in "${pairs[@]}"; do
  for model in smol oft; do
    for cell in original_A original_B swapped_A swapped_B; do
      CUDA_VISIBLE_DEVICES='' "$PY_INTACT" "$d/replay16.py" "$root" "$stage" "$model" "${pair%:*}" "${pair#*:}" "$cell" | grep -E '^(smol|oft)-'
    done
  done
done > "$out/audit.tmp"
LC_ALL=C sort "$out/audit.tmp" > "$out/audit.txt"
LC_ALL=C sort "$out/replayed"/*.json > "$out/audit.jsonl"
```

在独立复算副本中复制组 JSON、`audit.txt`、`audit.jsonl` 到 `codex-016/$stage`。保留对应的 013–015 公开记录，用 `python -B "$d/score16.py" "$stage" --write` 生成表格后运行上述复核命令。
