# Codex 007 · 逐帧过程记录

[计划与结果](../2026-12-17-codex-007-process.md) · [正式汇总](diagnostic.json) · [每条轨迹的索引](diagnostic.csv) · [开发汇总](dev.json) · [开发索引](dev.csv)

## 从公开记录复核

仓库根目录，Python 3.10+，保留断言。只需标准库。报告用 [004 清单](../codex-004/physical_v1.csv)、006 逐组结果及本次原始事件。先检查组、格子、设备配对、权重和首帧哈希，再按事件重算每条轨迹。报告不会读取模型和原始动作。

```sh
d=experiments/shared/codex-007
python -B "$d/test_report.py" -v
python -B "$d/report.py" dev
python -B "$d/report.py" diagnostic
git diff --exit-code -- "$d"
```

`diagnostic.csv` 的 `file` 加 `cell` 可定位到原始记录。一个文件对应同模型、同场景初态的一组四格。`original` 保持布局，`swapped` 交换 A、B 的起始 XY。后缀指定请求对象。`t_new` 为请求对象首次入篮，`t_old` 为另一候选首次入篮。原任务只检测 A，`source_done` 为环境首次报完成的时刻。时间以等待之后第一个动作记作 1，空值表示完整 280 步内未检测到对应事件。

每行 `runs` 是 `[连续帧数, 16 位非负事件码]` 的有序列表。最低位编号为 0。位 0 至 6 为 A，位 7 至 13 为 B，各自按顺序表示以下事件。

| 事件 | 单帧含义 |
| --- | --- |
| near | 末端站点到物体刚体原点的三维距离 ≤100 mm。未使用几何质心 |
| touch | 任一手指接触该物 |
| held | 包含本帧的连续 3 帧双指接触同一物体 |
| lift | 本帧保持上述抓持，且物体相对交接时升高 ≥50 mm |
| carry | 同时满足 lift 且物体与篮区站点的 XY 距离 ≤50 mm |
| inside | 该物满足环境的 In 谓词 |
| free_in | 在篮内且手指未接触场景中任何物体 |

位 14 表示另有候选外物体满足 held，位 15 表示手指接触场景中任一物体。稳定成功要求末 10 帧均为请求目标的 free_in。首抓取首个满足 held 的物体，候选外或同时抓持记 `other`。`contact_loss` 为抬升后连续 3 帧该物在篮外且无手指接触，之后再次满足 held 计 `regrasp`。这些指标允许重复和跳过阶段，不能直接说明意图。汇总按回合计曾出现该事件，离手候选可能包括正常释放。

索引将每条轨迹先按稳定与否划分，再将失败按未触及、触及但未抓持、抓持未抬升、抬升后未稳定互斥分类。`by_cell` 和 `by_source` 仍保留全部事件，不把曾进入某阶段解释成独立的该阶段能力。`pairs` 在相同布局内更换指令，将两条都首抓正确和两条都稳定分别计数。

## 从模型重跑

先按 [006 的安装说明](../codex-006/README.md) 准备 Linux、EGL、推理环境、资产、权重、路径和 004 交接向量。OFT 的仿真进程使用与 INTACT 相同的环境。`OFT_PYTHON` 为单独的推理解释器，`OFT_PYTHONPATH` 指向仓库根目录和推理依赖，`OFT_DIR` 下准备 `openvla-oft` 源码及完整的 `openvla-7b-oft-finetuned-libero-spatial-object-goal-10` 目录。参考[权重校验](oft.py)和[实测版本](dev/oft-0-0.json)。仿真与推理用继承的本地套接字通信，重置时传种子，动作请求只传当前指令、两路 256×256 RGB 和本体观测。物理事件只在评测器内记录。

以下命令在同一张已分配的 RTX 5090 上运行一个示例组。正式批对任务 3 到 6、初态 0 到 9 取笛卡尔积，按组序号在 5、6、7 号卡轮转。同模型同一卡可一次传多个 `任务号:初态`，按四格跳过已存在的 JSON。开发组单独运行 `0:0`。保留独立输出目录，完整公开报告需要收齐对应分组。

```sh
set -e
d=experiments/shared/codex-007
out=$(mktemp -d)
export CUDA_VISIBLE_DEVICES=5 MUJOCO_EGL_DEVICE_ID=5
"$PY_INTACT" "$d/process.py" intact "$out" reference.npz 3:0
"$PY_SMOL" "$d/process.py" smol "$out" reference.npz 3:0
"$PY_INTACT" "$d/process.py" oft "$out" reference.npz 3:0
"$PY_INTACT" "$d/check_actions.py" "$out"
```

`check_actions.py` 用 NumPy 核对原始动作的形状、范围、首步、首块和全程摘要。公开的事件区间可重算行为指标，不能还原图像或完整连续动作。动作文件仅在实验端保留。
