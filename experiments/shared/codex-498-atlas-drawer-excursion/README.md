# 两个行程，一样的终点 / Drawer stroke and return

同一个起点只替换 **four / eight** 一个词。手把顶层抽屉推入 4 或 8 cm，停留至少 1 s，回到初始位置再撤手；不能明显扰动 butter 或另两层。空动也能通过原生目标和撤手复原末窗。要区分听懂了数值还是总做同一套动作，先看每题实际轨迹，再看同起点的两题是否都完成。

**范围。** 8 个预登记起点，木柜在 kitchen 和 living 的初始交接未通过，未替换。其余 6 起点覆盖 main、kitchen、living、study 四个工作面，12 个请求，2 种行程语义。几何控制器只作资格：18 条都通过终点检查，12 条主动轨迹各自只通过本题，6 条空动对两种要求均不通过。它们不是策略成绩，不能并入 VLA 或 RUA 主表。该包是 **BDDL 与逐拍判分器**，不带模拟器、模型或认证服务。

## 一分钟自检（Python 3.10+，仅标准库）

从仓库根目录执行。解压自己从可信源码导出的 ZIP 后可直接在新目录运行同样命令，去掉 `scripts/` 即可。导出和登记均拒绝覆盖已有文件。不要执行来源不明的压缩包。

```sh
python -B -I -S scripts/vla_diag_drawer_kit.py example --text
python -B -I -S scripts/vla_diag_drawer_kit.py export drawers.zip
```

省略 `--text` 可检查全部校准轨迹的判据。`drawer_catalog.json.gz` 的 `ledger` 保留 8 个起点的去向，`starts` 只含合格的 6 个。每组含两份 `requests`（`<request>.bddl`、英文指令、种子、场景、复位与目标）、交接承诺 `screen` 与三个控制的派生信号 `controls`（four / eight / idle）。目录规范化 JSON 的 SHA-256 为 `1e60ce4c264d2215d9578e5f7dcd74b742e477de63e544e11c68f3cdb945c5bf`。在源码树中可另运行 `python -B -I -S experiments/shared/codex-498-atlas-drawer-excursion/build_kit498.py` 从两份封口证据重建并核对。对应实验 `2027-01-02-codex-498-atlas-drawer-excursion.md`。

## 用自己的执行端提交整组记录

1. 固定策略、权重、预处理与控制参数，计算配置承诺 `ACTOR_SHA256`（64 位小写 hex）。执行前按 `policy`、上层直写 `direct` 或小脑委托 `hybrid` 独立登记，保存输出的 `plan` 哈希至独立位置。配对比较两路时，除控制路由外应保持相同。由执行端持久登记每个 `key`，禁止补发、挑选成功或换标重做；本离线工具不能替你验证这份台账。

```sh
python -B -I -S scripts/vla_diag_drawer_kit.py register ACTOR_SHA256 hybrid plan.json
python -B -I -S scripts/vla_diag_drawer_kit.py score plan.json log.json --pin SAVED_PLAN_SHA256
```

2. 评测器按 `plan.jobs` 顺序执行全部 12 条。每题按固定 BDDL、种子、30 拍中性复位，匹配同一交接。`screen` 是**实测**交接记录（状态、初值、两视图、分割与本体承诺）规范化 JSON 的 SHA-256，不是传给策略的观测。组织者参考实现：仓库 `experiments/shared/codex-434-atlas-drawer-aperture/control434.py` 的 `Drawer`，`codex-498-atlas-drawer-excursion/robot498.py` 的交接采样，以及 `codex-367-atlas-depth-alignment/run367.py` 的 `pictures`。坐标、分割、目标数值、守卫、裁判信号、校准控制、种子和文件名不得泄漏给策略。不能匹配交接或少任一轨迹时不出整组成绩。

3. 只接受 20 Hz 锁步，280 拍，7 维有界 OSC 加夹爪（合计 7 维），首个达标或原生成功不停止。完整日志 JSON 为 `{"plan":"<登记承诺>","trials":[...]}`。每条含 `key, request, bddl, screen` 四项（对应登记行并由宿主核实），另有 `commands`（实收 `[280,7]` 小端 float32 连续字节的 SHA-256）、`sim_us`（14000000）、`control_wall_ns`（正整数，小于 120 秒，含控制期间观测、等待及执行，不含复位与回放）、`policy_wait_ns`（非负整数，控制内阻塞等待，不重复算重叠时段），以及 `signals`（每拍实写后 8 个整数）。哈希规范：对象用 `json.dumps(x, sort_keys=True, separators=(',',':'), ensure_ascii=True, allow_nan=False)` 的 ASCII 字节，不附换行。

| `signals` 列 | 定义 |
|---|---|
| 0–2 | 顶/中/下层 slide 关节绝对位置，µm，向内为正 |
| 3–4 | butter 相对交接的三维位移模长 µm、最小旋转角毫度 |
| 5 | 机械臂接触位或：顶层 1、中层 2、下层 4、柜体 8、butter 16 |
| 6–7 | 是否仍由原支撑面支撑、原生守卫是否满足（均为整数 0/1） |

4. `counts` 按 12 次执行计；`both` 按 6 对计，必须两个方向都通过且对题不通过。`foil_counts` 用另一条指令重判原信号，**不增加试次**。`native_guard20` 只要求末 20 拍下两层关闭；`returned20` 要求顶层回原位 ±12 mm 且无接触。完整成功还要求峰值正确、在目标 ±12 mm 连续至少 20 拍、有实际接触下的进退证据、旁物支撑/位姿及另两层全程安全。`strict` 禁止无关接触，`low_impact` 最多放开两拍，位移 5 mm、偏转 5° 及其他门槛不变。`first_hit`、`first_dwell`、`first_restore20` 为 1 起算拍号，未达为 null，另报 `longest_dwell`、`restore_lost` 和终点误差。`wall_minus_sim_ns` 带符号，不等于等待或持续物理时钟下的丢拍。

导入只检查结构、承诺和判据。`verified_simulation=false` 表示不能从外部日志认证执行、计时或代理身份；`matching_controls` 标注与已知校准信号逐值相同的条数（例如静止策略），需单独核查，不能把示范改名当作模型成绩。
