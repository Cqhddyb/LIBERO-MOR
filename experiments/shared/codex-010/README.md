# 相同抓持状态与篮口状态接管

[计划与结果](../2026-12-17-codex-010-handoff.md) · [配对表](diagnostic.csv) · [按物体和布局汇总](diagnostic.json) · [终点判据](endpoint.json) · [18 条末段回放](replay/)

在 4 个诊断场景各取初态 0 至 2，每组含原布局和交换布局下分别要求 A 和 B 的四格，共 48 个条件。E0 使用 007 的自然执行。E2 在控制器已正确抬升时接管。E3 在控制器已将物体搬到篮口时接管。接管时只重置模型，仿真保持连续。每次重建前缀都核对仿真状态、动作、双图、本体和逐帧事件。两个模型只接收当前指令、图像和本体反馈。

## 用公开记录复算

从仓库根目录运行以下命令。Python 3.10+，仅需标准库，保留断言。

```sh
d=experiments/shared/codex-010
python -B "$d/test_report.py" -v
python -B "$d/report.py" dev
python -B "$d/report.py" diagnostic
python -B "$d/endpoint.py"
python -B "$d/verify_replay.py"
git diff --exit-code -- "$d"
```

原始文件名为 `模型-任务编号-初态-控制器前缀步数.json`。控制组文件末尾的 0 表示控制器执行完整的 235 步。模型文件末尾 110、165 分别代表 E2 和 E3。`runs` 保留包括前缀在内的全程[事件码](../codex-007/README.md)。`first_in`、`first_clear_step` 按接管后第一步为 1 计时。`pair02` 比较 E0 和 E2，`pair23` 比较 E2 和 E3。`gain` 和 `loss` 按从前者到后者的方向计算。`_115` 以相同自主步数计，E2 只用前 115 步，E3 用全程。原主表使用相同总物理步数 280 步。

`endpoint.csv` 按窗口记录目标在篮、手指离开目标、手指离开所有场景物体三种嵌套条件。`target_touch` 表示末段至少有一帧接触目标。`other_touch_only` 表示整个末段没碰目标，但碰过其他物体。目标持续在篮仅由 In 谓词判断。手指接触统计使用 004 的 `Fingers` 检测器，涵盖场景对象字典中的刚体，不检测机械臂所有部件的碰撞。接触不等于有害干扰。

## 在仿真环境复跑

按 [007 环境说明](../codex-007/README.md) 配置模型、解释器、路径和 EGL。每个完整四格写一个 JSON，已完成的文件可跳过。使用新的私有输出目录。下例为一个正式组，完整复跑将任务编号替换为 3 至 6、初态编号替换为 0 至 2 的所有组合，同一组所有分支在同一张卡执行。开发检查只用 `0:0`，写到独立 `dev` 目录。

```sh
d=experiments/shared/codex-010
out=$(mktemp -d)/diagnostic
export CUDA_VISIBLE_DEVICES=5 MUJOCO_EGL_DEVICE_ID=5
"$PY_INTACT" "$d/handoff.py" oracle "$out" reference.npz 3:0:0
"$PY_SMOL"   "$d/handoff.py" smol   "$out" reference.npz 3:0:110 3:0:165
"$PY_INTACT" "$d/handoff.py" oft    "$out" reference.npz 3:0:110 3:0:165
```

`check_actions.py <diagnostic目录>` 在收齐 240 条后用 NumPy 核对原始动作。`replay.py 3 <diagnostic目录> reference.npz <新结果.json>` 对任务 3 复验，任务 4 至 6 分别运行。回放使用对应的控制组动作和模型后缀，需私有 NPZ 文件。公开 JSON 可重算终点和核对回放记录。重建每一帧的接触身份仍需仿真及原始动作。
