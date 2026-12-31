# 目标与位置正确时：动作执行诊断 / Execution probe

[登记及中止记录](../2027-01-01-codex-372-rua-frame-transfer.md) · [任务和严格物理规则](../codex-367-atlas-depth-alignment/README.md) · [第三方复算器](../../../scripts/vla_diag_rua_execution_card.py) · [动作变换](../../../scripts/vla_diag_rua_execution_probe.py)

这里由评测方给对目标类别和粗位置，**只测动作头**。不向控制器提供物体状态、复位编号、工作面名、参考轨迹或后续接触信息。需要知晓“大脑选对了吗，允许交权以后挽回了几题？”请看[权限配对卡](../codex-370-rua-paired-diagnostic-card/README.md)。这里没有视觉、语言路由、实时物理推进或策略重试，不能把成绩列为 RUA 或原生 VLA 整机分数。

## 四个条件

| 模式 | 允许读取的起始末端 x | 物理执行 |
|---|---|---|
| `calibrated` | 原值 | 逐字节原样 |
| `missing_x` | `None` | 逐字节原样 |
| `attenuated` | 原值 | 第 90 到 189 拍（从 0 计）只把归一化 OSC x 平移命令乘 0.5 |
| `combined` | `None` | 同一衰减 |

两组有无衰减的提案必须相同，干预前的动作、物理状态和信号必须分别相同。衰减不是把物体位移减半，不是关节角丢失，也不应把实写命令再输入衰减器。缺测时同一控制器要有预先声明的回退规则。若不消费 x，另记 NC，不要把没有提案变化解释成恢复成功。每个起点两条反向指令均测试，报告同时成功数。四种设置是配对对照，不是四批独立场景。

本例训练在 main 和 study 的 32 个起点，各有两条经独立验证的原生开发示教。每个目标和位置档有四条，其中两个工作面各两条。以初始公开 x 到两个训练均值的最近距离选择对应两条的逐拍均值；缺测时退回全部四条的均值。目标类别、几何档和工作面都在训练中出现，两组完整物体配对未参与**本轮**拟合。两种输入对应的条件化、平均范围和动作参数并不相同；对比不能证明任意策略都依赖这个输入，或证明预训练、架构、安装偏置是唯一原因。

## 自带示例与严格准入

在完整仓库根目录运行，Python ≥3.10，无需第三方包、模型、图形环境或 GPU。示例只读已完整核验的 [16 局先导](pilot/report.html)（8 和 80，4 请求），不是原 120 局全部通过。使用 `--out 新目录` 替换 `--verify 目录` 可生成自己的 HTML、逐局 CSV 和规范 JSON。`--verify` 逐文件重算，不接受替换文件或缺局。

```sh
python -B -I -S scripts/vla_diag_rua_execution_card.py --example --verify experiments/shared/codex-372-rua-frame-transfer/pilot
python -B -I -S -m unittest discover -s experiments/shared/codex-372-rua-frame-transfer -p 'test*372.py'
```

## Attach a deterministic head to a trusted evaluator

1. **Before execution**, commit a policy digest covering source, weights, demonstration split, input and action conventions, fallback for missing x, clock and replay policy. Choose at least two distinct, ascending [qualified indices](../codex-367-atlas-depth-alignment/requests.csv) not previously issued for that controller. `python -B -I -S scripts/vla_diag_rua_execution_card.py --register 0 1 --policy POLICY_SHA256` prints the plan and its separate digest. Registration is not permission or a simulator. Keep this plan, identifiers and raw evidence outside the policy worker. This probe measures an open-loop slide, not general online feedback: use [Open Control](../../../docs/vla_diag_rua_open_control.md) for agents that replan.
2. **Host only.** For each index, visit roles `0,1`, then the four modes in the printed order per role. Record the one-use key before issuing. Reproduce the committed neutral reset. Read `x_um = round(float(raw['robot0_eef_pos'][0])*1e6)` once. Deliver only the declared target, slot and `probe.observe(mode,x_um)` to the head. The slot within each target is `2*(y>0)+(x>-125)` from the fixed placement template in mm, not a measured pose. See [label](../codex-369-rua-alignment-authority/fit369.py) and [reference execution](run372.py). Only the host knows `mode`.
3. **Capture writes, not promises.** For zero-based ticks `0..279`, take a fresh 28-byte little-endian float32 `proposal`, `u = probe.apply(mode,t,proposal)`. Execute exactly one native step. Audit the actual step argument before and after. On concatenated byte tapes call `inspect_actions(mode,proposal_bytes,step_bytes)` from the card: it checks finite normalized values, all seven channels and the entire window. Keep the raw evidence private. Run an independent replay of the step bytes, never another policy query. A simulator warning or uncertain issue must not trigger a retry. Charge proposal, intervention and step to control wall time; physical time is 14 s at 20 Hz, elapsed cap 120 s, not continuous deployment timing.
4. **Projection.** Produce `{"plan": PLAN, "trials": [...]}` on the host only. Every trial has exactly the following fields; a self-reported `strict` is rejected. All digests are lowercase SHA-256. `pin` hashes canonical JSON (`json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii')`, no trailing newline); raw bytes use SHA-256 directly. The verified [example adapter](../../../scripts/vla_diag_rua_execution_card.py) projects out the study-specific motor bank index.

| Field | Host evidence |
|---|---|
| `key`, `x_um` | Registered key and unmasked initial reading. Never send either field to a missing-input policy. |
| `route` | `observed_um` (integer or null), `proposal`, `written`, `changed` from `inspect_actions` except `prefix`. |
| `step` | `sent` = written digest, `prefix` from inspection, `states90` = pin of the first 90 post-step state digests, `state91` = next state digest. |
| `motion` | Original [host contract](../codex-367-atlas-depth-alignment/run367.py): `key`, `start`, `commands`, `raw`, `states`, `signals` (280 × 16 evaluator integers), `sim_us`. |
| `wall_ns`, `replay_ns`, `replayed` | Two separately recorded positive elapsed times (not added); after exact independent replay match, `pin([x_um, step, motion])`. |

5. **Pin the complete projection independently**, then run `python -B -I -S scripts/vla_diag_rua_execution_card.py --ledger trials.json.gz --plan PLAN_SHA256 --seal PROJECTION_SHA256 --out my-report`. Replace `--out` by `--verify` to compare against a saved report. Public receipts check consistency; a party controlling both pins and the files could fabricate them. Score approval requires host custody and original evidence. No partial ledger is accepted by this command. Blank event fields never mean zero.
