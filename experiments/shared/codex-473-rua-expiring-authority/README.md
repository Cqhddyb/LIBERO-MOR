# 任务成功，是否需要上层回答？ / Would silence have worked?

[登记](../2027-01-02-codex-473-rua-expiring-authority.md) · [同题现场判断](../codex-443-rua-visual-release/README.md) · [停住等待的对照](../codex-472-rua-release-deadline/README.md) · [冻结的时间表](plan.json) · [复算结果](summary.json)

一条指令有两次独立的交接试验：第 150 拍（物体仍在高处）或第 210 拍（已降至原高附近）。每次交接后控制夹爪的授权**只持续原时间表的 40 拍**。任务仍有时间不表示回答还有权控制。每个时间表都保留三列：

- `no_reply`：上层不回答，全窗使用预定后备动作。
- `selected`：沿用同一后备动作，收到答复后只在剩余授权拍应用原选择（这里全为松手）。
- `opposite`：同一时刻改用反动作保持；并非另一个模型的预测。

三者六轴始终相同，包含交还后最初十拍的中性六轴。`last` 只保持上一拍的夹爪命令；`skill` 沿用该题预先固定的示教夹爪命令。只在原窗内接手，不顺延轨迹，窗后恢复同一原有后缀。按 50 ms 向上取整，原往返的 1/4 是敏感性分析，**不是实测加速**。示教按题提供，不是一个会泛化或实时重规划的策略。

## 严格成功：对照大脑完全不回答

**按实测往返扣时，使用原示教夹爪时系统 32/32 成功，但 0/32 个上层回答仍有控制权。** 高位有 17–56 拍任务余量，但 40 拍的夹爪授权已过期；近支撑时连一拍任务余量也没有。换成只保持上一拍夹爪，近支撑处严格成功变为 0/16。差异来自本地后备，不是上层回答。32 是同一 16 条请求在两个接手时刻的结果，不是 32 个起点。

| 交接 | 后备 | 等待 | 仍可用的回复 | 严格：无回答 / 原选 / 反选 | 原选改令 / 改变物理 | 原选救回 / 损害 |
|---|---|---|---:|---:|---:|---:|
| 高位 | 保持上一拍 | 原往返 | 0/16 | 16 / 16 / 16 | 0 / 0 | 0 / 0 |
| 高位 | 示教时间表 | 原往返 | 0/16 | 16 / 16 / 16 | 0 / 0 | 0 / 0 |
| 近支撑 | 保持上一拍 | 原往返 | 0/16 | 0 / 0 / 0 | 0 / 0 | 0 / 0 |
| 近支撑 | 示教时间表 | 原往返 | 0/16 | 16 / 16 / 16 | 0 / 0 | 0 / 0 |
| 高位 | 保持上一拍 | 1/4 | 16/16 | 16 / 0 / 16 | 16 / 16 | 0 / 16 |
| 高位 | 示教时间表 | 1/4 | 16/16 | 16 / 0 / 16 | 16 / 16 | 0 / 16 |
| 近支撑 | 保持上一拍 | 1/4 | 16/16 | 0 / 0 / 0 | 16 / 16 | 0 / 0 |
| 近支撑 | 示教时间表 | 1/4 | 16/16 | 16 / 16 / 16 | 0 / 0 | 0 / 0 |

每列分母 16。末两列是**原选相对无回答**的配对计数，而不是原选对反选。四分之一等待时，高位剩 11–21 拍，可写入的松手损害 16/16；两种后备在这里共用实写，不能相加为 32 个独立损害。近支撑剩 15–21 拍，原选与示教后备一字不差；反向保持虽改变 16/16 条物理轨迹，却没有改变严格结果。只有原选与反选严格结果不同，`selected_on_splits` 才有判断分母。两种动作都成功或都失败时，不能据此宣布上层选对或选错。

与[停住等待](../codex-472-rua-release-deadline/README.md)不同，这里没有插入静止拍、没有截尾。调度方式改变的是一组条件，不能单独归因于通信、计算、相机缓存或策略能力。没有新调用。128 行每行三列共享 96 个不同的初态—实写组合，其中 32 个直接引用已核 443 原件；[新增 64 个](treatments.json.gz)均由不同进程独立回放。不能把 384 个格子写作 384 次执行。

## 复核与自己的接入

从仓库根目录，Python 3.10+，只需标准库。`example` 可去掉 `--text` 读逐项 JSON，或传 `--out NEW_FILE`，不覆盖旧文件。第二条核对独立汇总。公开证据只含脱敏信号和回放承诺，复核不运行模拟器或模型。

```sh
python -B -I -S scripts/vla_diag_rua.py example expiring-authority --text
python -B -I -S experiments/shared/codex-473-rua-expiring-authority/reader473.py
python -B -I -S -m unittest discover -s experiments/shared/codex-473-rua-expiring-authority -p 'test*473.py'
```

[通用工具](../../../scripts/vla_diag_rua_expiring_authority.py)的三份源动作依次为原选、反向、原技能，三份实收依次为无回答、原选、反向。原始无头小端 float32、逐行 `[T,7]`、归一化到 `[-1,1]`。三份源动作的窗外部分须一致，窗内两支只能夹爪不同且每拍不同；技能只取夹爪，绝不替换共同六轴。以下纳秒数只示范格式。

```sh
python -B -I -S scripts/vla_diag_rua_expiring_authority.py open.bin hold.bin skill.bin --handoff 150 --window 40 --policy skill --mode full --roundtrip-ns 1950000000 --received silent-rx.bin open-rx.bin hold-rx.bin
```

不传 `--received` 只预览。`status=slot_expired` 表示回答到时任务尚有余拍但授权已结束；`task_expired` 表示任务也无剩余；两者都不代表选错。`active` 也未必改令，`changed_vs_no_reply` 单列两支与后备不同的拍数。此工具只验证时间、命令与实际交付边界，不凭动作自行裁决结束状态。要验证物理贡献，还要有同起点的真实执行与独立回放证据。

We test whether the high-level choice can change the outcome, not just whether the system succeeds. `rescue` counts failures of the silent branch that become strict successes; `harm` is the reverse. Neither controller receives extra ticks. The two valid replies, two handoffs and two fallback policies share observations and physics where applicable. Do not treat the rows as independent scenes or as new closed-loop model runs.
