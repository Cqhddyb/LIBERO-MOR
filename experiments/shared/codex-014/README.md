# 从传感器到在线纠偏的配对实验

| 记录 | 操作 | 核对点 | 正式汇总 |
| --- | --- | --- | --- |
| [012](../2026-12-17-codex-012-sensors.md) | 在相同状态分别换旧图像、位姿或夹爪读数，另改 X 读数 | 初始物理状态、指令及种子相同，观测只改指定字段，重复干净一致 | [命令](../codex-012/diagnostic/response.csv) · [输入强度](../codex-012/diagnostic/lag.csv) · [X 方向](../codex-012/diagnostic/direction.csv) |
| [013](../2026-12-17-codex-013-execution.md) | 重放 012，另在抬升后保持策略输出，强制下发短时开夹命令 | 物理前缀、实际交给环境的动作与接触结果相互独立地记录 | [物理响应](../codex-013/diagnostic/physical.csv) |
| [014](../2026-12-17-codex-014-feedback.md) | 保留动作队列，首次重规划时换一次反馈 | 两个故障分支的前缀相同，替换反馈后验证下一块动作 | [反馈比较](diagnostic/feedback.csv) |

源任务 3–6 各 3 个初态，每初态含两种布局和两种目标。每模型 48 个配对条件，每个原始组合的四格共用源任务和初态。开发只用任务 0 初态 0。源任务 7–9 未参与。012 在第 36、110 和 130 步分别查询重置的策略。110 步时物体已抬升。130 步的掉落来自 011 的 20 步强制开夹，和 013、014 从第 110 步起覆盖 8 步的干预不同。

## 怎么读数据

- 012 的输入摘要顺序为外部 RGB、腕部 RGB、末端位置、四元数、两指关节位置。`changed` 只存与干净不同的字段下标及摘要。`input_changed` 指接口原始读数有变化。`action_changed` 指浮点命令最大绝对差超过 1e−6。模型只接收五路观测和指令。策略输出是适配器返回的归一化七维动作，取每次重置后的前八步，保留原模型的队列长度。
- 013 的 `policy_changed` 比较动作摘要，逐位比较比 012 的数值阈值更严格。`override_blocks` 只统计在策略输出之后改写了命令的窗口。物理量是末帧对配对干净末帧的距离，按条件取中位数。`fingers_mm` 为两指关节向量的欧氏差，`target_mm` 为物体刚体原点的位置差。接触掩码 0、1、2、3 依次表示无、左、右和双指接触。第 110 步后 `held` 为末三步连续双指接触，`drop` 为末三步均无接触且相对分叉点下降至少 50 mm，未决数为 `n − held − drop`。
- 014 每个条件有三条轨迹。A 正常执行。B、C 前八步实际命令的夹爪部分被置为张开。B 一直用自己看到的输入，C 仅在第一次重规划用 A 的完整观测，随后恢复自身反馈。处理点在 [SmolVLA](../../../vla_diag_layer3/adapters_extra.py#L368-L373) 和 [OFT](../../../libero/libero/benchmark/vla_adapters.py#L520-L558) 的队列耗尽时，两者分别在执行 10、8 步后读取新观测。因此两个模型有不同的物理反馈时刻。两者的第一次重规划都只替换一次观测。后继动作没有被直接改写。
- `all` 含每个模型全部条件，`confirmed` 仅含该模型在 013 的 open8 确认脱手的条件。`after` 从首次重规划起算，8 和 40 步分别为 0.4 秒和 2 秒。输入变化和响应列始终描述首次重规划及其前八步，两个终点共享。`A_mm` 等为当前手到目标的距离中位数。`paired_C_minus_B_mm` 逐条件计算 C 减 B 再取中位数。`closer` 计正差超过 1 mm，`farther` 计负差低于 −1 mm。`gained` 和 `lost` 为 B 相对 C 的持续双指接触得失。接近、接触、重新抬升和任务完成应分别解释。

## 正式组逐条件比较

![配对反馈改变带来的手与目标距离差，按模型和重规划后经过时间分组](feedback.png)

每个模型的上下两幅图由同一组条件组成，每三列是三个初态。每个源任务下按原位 A、原位 B、交换位置 A、交换位置 B 排列。正值表示取得真实反馈时离目标更近，负值表示更远。所有柱均以两分支同时刻的手到目标距离相减。物体也在运动，不能将差值解释成手的路径长度。用 Matplotlib 3.10.9 运行 `python experiments/shared/codex-014/figure.py` 可重绘。

## 公开复核

在仓库根目录运行，Python 3.10+ 标准库，不加 `-O`。默认校验已有表，加 `--write` 才会写入 CSV。输入为 011 至 014 的逐条件 JSON。检查关联、事件与距离，可复算所有汇总表。公开动作摘要不能还原连续命令，独立核验原始动作需有私有 NPZ 或重跑生成。

```sh
s=experiments/shared
python -B "$s/codex-014/test_chain.py" -v
for stage in dev diagnostic; do
  python -B "$s/codex-012/summarize.py" "$stage"
  python -B "$s/codex-013/physical.py" "$stage"
  python -B "$s/codex-014/verify14.py" "$stage"
done
```

## 仿真复跑

按 [007](../codex-007/README.md) 配置模型与 EGL，按 [011](../codex-011/README.md) 在工作目录下的 `phase11/{dev,diagnostic}` 生成相应的 JSON 和 NPZ。设置 `CUDA_VISIBLE_DEVICES` 与 `MUJOCO_EGL_DEVICE_ID` 为同一张空闲卡。以下使用单张卡顺序执行开发组，`PY_INTACT` 也是 007 的 OFT 父进程解释器。正式组改为 `stage=diagnostic` 并在循环中传入十二个任务初态组合。运行前确定当前路径下 `phase12` 至 `phase14` 的输出目录独立，不与其他版本的结果混用。

```sh
s=experiments/shared
ref="$s/codex-004/phase4-reference.npz"
stage=dev
for pair in 0:0; do
  for model in smol oft; do
    py="$PY_SMOL"
    if [ "$model" = oft ]; then py="$PY_INTACT"; fi
    "$py" "$s/codex-012/probe.py" "$model" "phase12/$stage" "phase11/$stage" "$ref" "$pair"
    for cell in original_A original_B swapped_A swapped_B; do
      CUDA_VISIBLE_DEVICES='' "$PY_INTACT" "$s/codex-013/replay.py" . "$stage" "$model" "${pair%:*}" "${pair#*:}" "$cell"
    done
    "$py" "$s/codex-014/feedback.py" "$model" "phase14/$stage" "$ref" "$pair"
  done
done
"$PY_INTACT" "$s/codex-012/summarize.py" "$stage" --root phase12 --ref phase11 --archives --write
"$PY_INTACT" "$s/codex-013/physical.py" "$stage" --root phase13 --ref phase12 --write
"$PY_INTACT" "$s/codex-014/verify14.py" "$stage" --private . --write
```
