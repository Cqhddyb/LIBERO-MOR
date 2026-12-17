# 目标上方接管与掉落恢复

[计划与结果](../2026-12-17-codex-011-recovery.md) · [开发汇总](dev.json) · [逐格开发数据](dev.csv)

[正式汇总](diagnostic.json) · [逐条件表](diagnostic.csv) · [等自主时间分析](matched.json) · [等时间配对表](matched.csv)

![两个模型在四个任务族、48 个配对条件上的抓持与放置情况](conditions.png)

图中各列为同一条件。每个三元组从左到右依次为初态 0、1、2。绿格表示目标持续入篮且脱离手指，橙格表示抓持过目标但未达到主终点，灰格表示未抓住目标且未达到主终点。最后一行仅表示固定控制器的首次检查，三个叉号在追加控制器检查中均找到了成功轨迹。四列组标题为源任务的 A 物体，B 指令会要求同场景内的另一物体。

## 复算公开数据

在仓库根目录使用 Python 3.10+ 标准库，保留断言。计分器先复核 010 与 007 的配对记录，随后检查 011 的初态、模型版本、控制器动作摘要、物理状态、图像、本体和事件。原始动作仅留在计算节点。

```sh
d=experiments/shared/codex-011
python -B "$d/test_score.py" -v
python -B "$d/score.py" dev
python -B "$d/score.py" diagnostic
python -B "$d/matched.py"
python -B "$d/verify_witness.py"
git diff --exit-code -- "$d"
```

每条记录都保留完整的 [007 事件码](../codex-007/README.md)，含控制器前缀。所有模型统计从接管后第一步算起。位置变化相对于等待 10 步后的初态。`approach_xy_mm` 和 `approach_z_mm` 相对初始几何抓取点。`fall_mm` 是第 110 步到第 130 步的目标高度差。

- `e0` 使用 007 的 280 步。`e1` 在第 36 步后自主执行 244 步。`e2` 和 `e3` 复用 010 的 170 步和 115 步。`release115` 统一看接管后第 106 至 115 步。
- `hold` 和 `drop` 共享前 110 步，第 111 至 130 步保持夹紧或强制张开。主窗口用后续 150 步，`_235` 使用同一条轨迹的后续 235 步。`hold` 接管时已抓住目标，后续检测到 `held` 可能只是维持抓持。`drop` 通过脱离检查后才可把 `held` 解读为重新抓持。
- `first_target` 指首次检测到稳定抓持时只抓住目标。`first_other` 包含抓到其他物体及多物体同时抓持。`no_grasp` 表示未检测到任何稳定抓持。`held` 和 `lift` 等记录窗口内是否曾出现该事件，不要求事件发生在同一次抓取。
- `in_10`、`target_free_10`、`clear_10` 是末 10 帧的嵌套判据，依次增加持续在篮、未接触目标、未接触任何检测范围内的场景物体的要求。`lost_release` 表示曾连续 10 步目标在篮且脱离手指，到窗口末未保持。`gain`、`loss`、`both`、`neither` 按文件中分支的先后顺序配对。

`matched.json` 中 `all` 包含 48 个条件，`eligible` 是 E1、保持及掉落均符合门槛，且原控制器能从掉落状态稳定完成的 45 个条件。`witnessed_primary` 给出保持与掉落通过门槛且有原控制器成功见证的主表数据。`witness.json` 和 `grid.json` 是对三个原控制器未通过条件的额外检查，未用于调整模型分母。`figure.py` 可选用 Matplotlib 3.10.9 重绘上图。

## 仿真复跑

按 [007 环境说明](../codex-007/README.md) 设置权重、解释器和 EGL。下例仅跑正式组的第一个初态。完整实验在三个模型参数下分别传入所有任务 3 至 6 与初态 0 至 2 的组合。每组分支在同一张卡运行。开发组写入 `dev` 且只传 `0:0`。任务和初态之间用英文冒号分隔。模型只接收接管后的图像、本体和指令。离线校验仅用完整的 JSON 和 NPZ，CPU 追加检查从相同初态重建掉落前缀。

```sh
d=experiments/shared/codex-011
out=$(mktemp -d)/diagnostic
export CUDA_VISIBLE_DEVICES=1 MUJOCO_EGL_DEVICE_ID=1
"$PY_INTACT" "$d/recovery.py" oracle "$out" reference.npz 3:0
"$PY_SMOL"   "$d/recovery.py" smol   "$out" reference.npz 3:0
"$PY_INTACT" "$d/recovery.py" oft    "$out" reference.npz 3:0
# 收齐十二组后再运行以下三条命令
"$PY_INTACT" "$d/verify_actions.py" "$out"
CUDA_VISIBLE_DEVICES='' "$PY_INTACT" "$d/witness.py" "$out" "$out/../witness.json"
CUDA_VISIBLE_DEVICES='' "$PY_INTACT" "$d/grid.py" "$out" "$out/../grid.json"
```
