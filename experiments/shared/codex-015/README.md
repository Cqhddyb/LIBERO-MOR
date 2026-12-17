# 015 · 执行偏差后的首次反馈与长期恢复

[计划与结果](../2026-12-17-codex-015-long-recovery.md) · [主要终点](diagnostic/primary.csv) · [事件时间窗](diagnostic/events.csv) · [分支明细](diagnostic/conditions.csv) · [首达时间](diagnostic/timing.csv) · [互斥结果](diagnostic/outcomes.csv)

研究问题是，夹爪受干预后，策略第一次重新读取传感器时获得的反馈，会怎样影响后续接近、重抓和最终放置？015 复用 [014](../codex-014/README.md) 的模型、任务、配对、种子和完整短窗口。延长同一批轨迹可以检验短时现象能否持续，尚不能验证新任务泛化。

## 一次配对如何产生

- `dev` 为源任务 0 初态 0。`diagnostic` 为源任务 3–6 各三个初态，每组包含两种布局和两条指令的四格。文件名由模型、源任务号、初态号组成。`cell` 结尾的 A/B 是指令目标，与下文的分支号无关。每模型 48 格，共 96 组三分支。任务 7–9 不参与。
- 在真值控制器第 110 步、已夹住并抬高目标至少 50 mm 时接管。重置策略并设种子 `60100 + 100 × 任务号 + 初态号`，以 20 Hz 连续执行 235 步，全程不因达标提前结束。A 正常执行。B/C 只在前 8 步将实际下发的夹爪命令覆盖为张开，保留模型原始输出。
- 首次重规划发生在已执行 H 步时，SmolVLA 为 10，OpenVLA-OFT 为 8。B 读取自身实时反馈，C 仅此一次读取 A 同时刻的外部图像、腕部图像、末端位置、四元数和夹爪关节位置。后续都读取自身观测。指令不变，控制器物理状态未替换。
- 全体条件为主要分母。`confirmed` 沿用 013 第 8 步连续三步无目标接触且相对接管下降至少 50 mm 的条件，`unresolved` 是其余条件。这一标记取自 B/C 共同的故障前缀，A 只作为同格正常参考。分层发生在首次反馈替换之前。两模型的子集及首次反馈时刻可能不同。

## 计分与复核边界

**主要终点**为第 235 步结束时，连续最后 10 步目标在篮内且手指未接触任何受监测场景物体。逐模型报告各分支成功数、两故障分支均成功、仅 B、仅 C、均失败及 `(仅 B − 仅 C) / n × 100` 个百分点。`task_i` 只取源任务 i，`omit_i` 去掉整个源任务 i。后者用于观察对任务组成的敏感性。四格与同源初态有相关性，不能当作独立重复。

每个 `paths` 条目的 `events` 为 235 字节的十六进制表示。一字节对应一次实际执行后的状态，从低到高六个位分别表示左指碰目标、右指碰目标、任一指碰受监测物体、目标在篮内、末端站点距目标刚体原点不超过 100 mm、目标比等待结束时高至少 50 mm。接触对象限于 [Fingers](../codex-004/oracle.py#L44-L64) 检测的场景物体。`policy235`、`sent235`、`trace` 为完整策略输出、实际下发命令、仿真状态序列的 SHA-256。无数字后缀的 `policy`、`commands` 和 `contacts` 沿用 014 的 H+40 短窗。

`conditions.csv` 的 `*_first` 为相对首次重规划的首次达标步数，空白表示观察结束时仍未达到。`*_end` 只看终点。`events.csv` 中的 40、100、200 从 H 后起算，`end` 为接管后第 235 步。`ever` 为窗口内曾达到，`now` 为窗口末仍达到。`timing.csv` 只对达成者取中位数，同时列未达到数。步数除以 20 得到秒数。

| 事件 | 操作性判据 |
| --- | --- |
| `near` / `touch` | 进入 100 mm 范围 / 任一指接触目标 |
| `held` / `lift` | H 后连续三步双指同时接触目标 / 该接触段内同时满足高度阈值 |
| `regrasp` / `relift` | 连续三步无目标接触后再次达到 `held` / 重抓段内达到高度阈值。无接触段可以出现在前 H 步 |
| `placed` | H 后连续十步目标在篮内且手指与受监测物体无接触。允许此前未出现合格重抓 |

`outcomes.csv` 为附加描述，按表头从左至右只计入首个符合条件的类别。依次为最终稳定放置、曾稳定但未保持到终点、重新抬升但未稳定、重抓未重新抬升、触碰未重抓、接近未触碰、未接近也未触碰。事件可以跳过和重复。接触与高度阈值不能判定策略意图、显式监测或失败的内部原因。

## 终点失分的补充核查

在看到正式结果后另行登记了两项核查。它们使用原始的判据与分母，主表仍为 `primary.csv`。

- [末窗分解](diagnostic/terminal.csv)的 `all` 覆盖全部轨迹。`stable_lost` 是曾连续十步达标但在结束时未保持的子集。`inside` 表示末十步始终在篮内，`not_always_inside` 表示至少一步不满足。`clear` 无接触，`target` 至少一次碰到目标，`other_only` 只碰到其他受监测物体。`outside_after_first` 仅统计 `stable_lost` 中从首次达标后到结束时至少一次未满足入篮谓词的轨迹。
- [接触对象](diagnostic/contacts.csv)来自[末十步回放](diagnostic/contacts.jsonl)。每行对应一个条件，含三分支每步的物体名和左右指接触掩码，1 为左指、2 为右指、3 为双指。独立核对原事件中的目标掩码和任意接触位。`stable_lost_inside` 和 `stable_lost_outside` 按首次达标后是否始终满足入篮谓词，进一步拆分 `stable_lost`。前者始终满足，后者至少一步未满足。按整个末窗中接触过的对象类别组合对每条轨迹计数一次。`basket` 只含 `basket_1`，`other` 指除目标与篮子外的受监测物体。混合组合可能来自不同时间步。记录不含机械臂其他部件，不能凭接触判定碰撞造成损坏。

## 公开复算

在仓库根目录用 Python 3.10+ 标准库运行，保留断言。默认只校验已有表格。`score15.py` 同时检查逐格 JSON 与 013、014 和 `audit.txt` 的关联。`crosscheck15.py` 直接对事件字节做滑动切片，独立核对首次和末步事件、各时间窗、分层、配对和首达时间。建议同时运行 [012–014 的复核](../codex-014/README.md#公开复核)。

```sh
d=experiments/shared/codex-015
python -B "$d/test15.py" -v
for stage in dev diagnostic; do
  python -B "$d/score15.py" "$stage"
  python -B "$d/crosscheck15.py" "$stage"
  python -B "$d/outcomes15.py" "$stage"
  python -B "$d/terminal15.py" "$stage"
  python -B "$d/contacts15.py" "$stage"
done
```

`audit.txt` 每行记录已完成 CPU 回放的组、格与组文件摘要。公开数据可以核对计分与记录完整性。重现物理回放还需私有动作数组或本地重新生成。回放使用同一仿真器及接触定义，尚无独立人工标注。

## 仿真复跑

在独立实验目录按 [007](../codex-007/README.md)、[011](../codex-011/README.md) 和 [014](../codex-014/README.md#仿真复跑) 生成前置数据并配置环境。令 `root` 指向包含 `phase11`、`phase13`、`phase14` 的目录，`CUDA_VISIBLE_DEVICES` 与 `MUJOCO_EGL_DEVICE_ID` 指向同一张空闲卡。以下 Bash 示例为开发组。正式组将 `stage` 设为 `diagnostic`，把 `pairs` 改为 `({3..6}:{0..2})`。每组 JSON 在动作归档后写入。若中断，仅重新调度未完成组，完整组须通过回放校验。

```bash
set -euo pipefail
s=experiments/shared
d="$s/codex-015"
stage=dev
pairs=(0:0)
out="$root/phase15/$stage"
mkdir -p "$out"
for model in smol oft; do
  py="$PY_SMOL"
  if [ "$model" = oft ]; then py="$PY_INTACT"; fi
  "$py" "$d/longrun.py" "$model" "$out" "$s/codex-004/phase4-reference.npz" "$root" "${pairs[@]}"
done
for pair in "${pairs[@]}"; do
  for model in smol oft; do
    for cell in original_A original_B swapped_A swapped_B; do
      CUDA_VISIBLE_DEVICES='' "$PY_INTACT" "$d/replay15.py" "$root" "$stage" "$model" "${pair%:*}" "${pair#*:}" "$cell" --contacts "$out/masks" | grep -E '^(smol|oft)-'
    done
  done
done > "$out/audit.tmp"
LC_ALL=C sort "$out/audit.tmp" > "$out/audit.txt"
LC_ALL=C sort "$out/masks"/*.json > "$out/contacts.jsonl"
```

在专用复算副本中把生成的组 JSON、`contacts.jsonl` 和 `audit.txt` 放入 `codex-015/$stage`，保留同批次 013、014 记录。依次在 `score15.py`、`outcomes15.py`、`terminal15.py` 和 `contacts15.py` 的阶段名后加 `--write` 生成各 CSV，再执行公开复算。不要把连续动作文件或模型权重提交到共享目录。
