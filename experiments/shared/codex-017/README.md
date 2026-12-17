# 017 · 放置评分时点与执行偏差后的两路相机

[逐步登记与结果](../2026-12-17-codex-017-natural-cameras.md) · [自然执行](diagnostic/natural_summary.csv) · [同条件计时](diagnostic/timing_summary.csv) · [首次达标后保持](diagnostic/retention.csv) · [相机结果](diagnostic/camera_summary.csv) · [配对得失](diagnostic/camera_effects.csv) · [位置和旁物](diagnostic/camera_strata.csv)

## 同一条轨迹，什么时候打分？

![正常接管两模型成功数之差。横轴为含 110 步前缀的物理步数。严格档的差值跨过零线，宽松档始终为正。](diagnostic/sweep.png)

图中每个点都给同一批正常接管轨迹评分。每个模型 48 个条件，纵轴为 OFT 成功数减去 SmolVLA 成功数。每个时点取含该步的最后十步，正值表示 OFT 完成数更多。严格档要求目标持续在篮内，手指没有接触受监测场景物体。宽松档只允许额外接触 `basket_1`。第 345 步仍为原接管终点。连续 66 个时点共用数据，不能当成 66 次独立重复。

- [007 自然执行](../codex-007/README.md) 从初态开始，三模型各 160 条、280 步。`natural17.py` 在 CPU 逐步核对手指接触、双候选事件、首次环境 done 与动作、交接状态的摘要。`natural.jsonl` 按组存来源 SHA 和逐步接触，键为从 1 开始的步号。`steps=280` 且对应事件的任意接触位为 0 时省略该步的空字典。未受监测的表面无法据此推断。`natural_conditions.csv` 的 `entry` 是首次入篮时刻，`strict_first`、`relaxed_first` 是首次连续达标十步的末步。`natural_motion.csv` 中位移和转角的起点为初态交接或第 270 步，阈值仅供复查。
- [016 正常接管 A](../codex-016/README.md) 在参考控制器抬起目标的第 110 步接管，自主执行 235 步。[时点对齐表](diagnostic/timing_conditions.csv)每个模型匹配 48 个自然执行条件。`physical280` 在接管后第 170 步评分，`autonomous235` 对两路取各自第 235 个自主步。`entry20/60/100` 取每条轨迹首次入篮后指定步数结束的十步窗，仅比较双方都有足够记录的配对。各个计时方案的分母独立列出。`sweep.csv` 收录全部相邻时点，`transitions.csv` 展示两端的变化及接触类别，未保持入篮优先标为 `outside`。
- `retention.csv` 从第一次连续十步严格达标的末步 t 起，检查 t+1 到 t+20 每一步，20 Hz 下恰为一秒。`ever` 是曾经达标数，`followed` 是达标且有完整后续记录数。`strict20`、`relaxed20` 共用这批首次严格达标者。它们衡量一秒保持，不等价于策略主动停止。`timing17.py`、`sweep17.py` 和 `strata17.py` 均为已见结果后的探索性分析。

## 一次换图的四个条件

| 首次重规划的画面 | 腕部来自自身 | 腕部来自正常路径 |
| --- | --- | --- |
| 外部来自自身 | B | F |
| 外部来自正常路径 | G | E |

固定本体为当前受扰轨迹自身的末端位置、四元数和夹爪关节位置。正常画面来自同格、同模型、同一时刻的 A。前 8 步将实际夹爪命令强制改为打开。策略原队列保留。OFT 在第 8 步后读图，SmolVLA 在第 10 步后读图，后者多执行两步队列动作，差 100 ms。只换这一次，之后每条路径都恢复自身传感器反馈。混合视角可能不一致，结果不衡量长期遮挡或模型内部是否察觉脱手。

`mix17.py` 重跑 A/B/C/E 至 H+8，逐步对照历史记录。C 是 015 的双图和本体均来自正常路径的校验分支。新增 F/G 各 235 步。`replay17.py` 关闭图像后重放 B/F/G，逐步核对动作、状态、事件和末窗接触。B 还与 016 交叉核查。`audit.txt` 收录每个模型条件的文件摘要，`audit.jsonl` 收录相应回放。`score_camera17.py` 用 016 的已核验 B/E 和新增 F/G 计算四路配对。

- 外部相机用 B−G、F−E，腕部用 B−F、G−E。左侧使用该路自身反馈。`gain` 是仅左侧达到，`loss` 是仅右侧达到。[交互](diagnostic/camera_interaction.csv)以 B−G−F+E 计算。输入列核对两路图像哈希，`changed_next8` 表示第二段动作前八步的字节是否改变。
- [每条轨迹](diagnostic/camera_conditions.csv)记录重规划后首次事件的相对步数。目标连续三步脱离手指后，重规划后再次连续三步双指接触计重抓。当时距初始物高至少 5 cm 计重新抬升。013 的 `confirmed` 固定在第八步，未确认组也可能稍后脱手。`camera_strata.csv` 按 004 目标初始槽位、四格与确认状态分层。`other_total3` 和 `other_run3` 分别检查整个 235 步内累计和连续接触旁物至少三步，排除目标和篮子。连续步的物体实例可能不同。
- 开发仅任务 0 初态 0。正式任务 3–6，初态 0–2（自然执行另含 3–9），每初态四格共用场景。种子 `60100 + 100 × 任务号 + 初态号`。源任务仅四个。分层计数用于定位，不能据此推断模型总体能力。保留任务 7–9 未用于本轮。

## 复算

在仓库根目录用 Python 3.10+ 运行以下命令，勿使用 `-O`。不需要显卡、权重或原始动作。四个评分脚本和时间扫描默认逐表核对，`--write` 用于在独立副本重建表格。图可另用安装了 Matplotlib 的 Python 运行 `plot17.py` 生成。

```bash
set -e
d=experiments/shared/codex-017
for stage in dev diagnostic; do
  for check in score_natural17 timing17 sweep17 score_camera17 strata17; do
    python -B "$d/$check.py" "$stage"
  done
done
python -B "$d/test17.py"
```

重新跑物理回放需 004/006 的同版仿真环境、任务与初态。自然执行使用 007 的原始 JSON 与动作归档，`python -B "$d/natural17.py" "$root/phase7" "$root/phase17" dev --workers 3`。把 `dev` 改成 `diagnostic` 复现正式分组。相机模拟沿用 [016 的环境与调用方式](../codex-016/README.md)，另备 `phase16` 动作和记录。将 016 示例的输出目录改为 `phase17`，脚本改为 `codex-017/mix17.py` 和 `codex-017/replay17.py`，保留 011、015、016 为只读输入。将每组 JSON、`natural.jsonl`、`audit.txt` 与 `audit.jsonl` 放入独立复算副本相应分组目录。公开校验可以复算指标并检查摘要关联，独立的仿真复跑仍需原始动作。
