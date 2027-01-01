# 同一个画面，碰哪个、碰几次？用自己的策略跑四联任务

[预登记](../2027-01-01-codex-412-atlas-contact-hybrid-host.md) · [物理资格与失败排除](../codex-410-atlas-contact-count/README.md) · [命令行与计分](../../../scripts/vla_diag_contact_host.py) · [仿真端](../../../scripts/vla_diag_contact_runtime.py) · [双进程策略接口](../codex-403-atlas-paired-hybrid-host/README.md)

**在同一场景下按四条不同指令操作：只用手指碰 A 一次、A 两次、B 一次、B 两次，然后撤手。** 起始画面、物体与名义目标均相同，什么都不做也能通过末窗位置判定。合格面板含 15 个起点、60 条请求、8 种操作语义、4 个工作面。一次至少交一整组。`410-11` 未通过物理资格，不能拿成功的半组补数。

## 先在 CPU 核对示例

在仓库根目录，Python 3.10+ 标准库。评分不会导入策略、生成新控制或启动仿真。

```sh
H=scripts/vla_diag_contact_host.py
D=experiments/shared/codex-412-atlas-contact-hybrid-host
python -B -I -S "$H" list
python -B -I -S "$D/test412.py"
python -B -I -S "$H" score --plan "$D/transport.json" --evidence "$D/transport.json.gz" --pin e1e2827af50137c70ede700c669c83fa9f2339113c1fc488d29e4ccede9935d5 --seal 4fa16395f661a7c794c1eedf9428f8fde9dffaae33624a1ece4dbdaa3d5ef200 > example-card.json
```

[示例](transport.json.gz)是两个固定程序在 `410-00` 的真实 MuJoCo 传输负控，不是模型成绩。四种指令送达到策略的输入不同；程序没有求解任务，发出相同的微小连续动作。**终态 4/4，指定指端接触 0/4，严格和宽松均 0/4。** 四条轨迹均通过另一进程逐拍回放，四路命令、状态和原始接触一致。

| 传输与计时 | 四条合计 |
|---|---:|
| 实写控制拍 / 确认回放 | 1,120 / 4 |
| 直控块 / 技能块 | 28 / 28 |
| 技能按期交还 / 尚有余量 / 下一块上层实际写入 | 28 / 24 / 24 |
| RGB 请求 / 采样 / 缓存命中 | 168 / 112 / 56 |
| 控制墙钟 / 模拟时钟 | 22.274 s / 56.000 s |
| 其中上层等待 / 技能等待 / 相机 | 0.098 s / 0.041 s / 2.129 s |

四局各有一次交还发生在预算耗尽时。这是正常交还，不是可再行动机会。两种非二值夹爪指令（−0.375、−0.625）和其他六维动作按原始 float32 字节核对。锁步下模拟可比墙钟快，负差不是负推理时间，命中数也不是省时估计。

## 接入新模型

复用 [403 的 Python 接口与环境](../codex-403-atlas-paired-hybrid-host/README.md)。实现 `Policy.reset()`、`Policy.predict(obs)`，输入只有当前文字、双 RGB、末端位置与四元数和夹爪读数。返回连续归一化 `float32[H,7]`，上层可返回 `None` 委托独立技能。`1 ≤ H ≤ 20` 且整除 280，全部维度限 `[-1,1]`。可信工作端每题新开；本机 Windows Python 3.10.22、MuJoCo 3.4.0、GLFW、CPU 模式。并非可安全运行恶意提交的沙箱，必须另行隔离不受信任的策略。不要向策略开放裁判、控制样例、题目编号或数据集。

```sh
python -B -I -S "$H" freeze --quartet 410-00 --upper brain.py --skill motor.py --chunk 20 --config CONFIG --plan my-plan.json
python -B -I "$H" run --upper brain.py --skill motor.py --plan my-plan.json --pin PIN --store PRIVATE
python -B -I -S "$H" score --plan my-plan.json --pin PIN --evidence PRIVATE/batch-PIN/evidence.json --seal SEAL > my-card.json
```

- 纯直控去掉两处 `--skill motor.py`。可重复 `--quartet`，或改成 `--all`。`CONFIG` 是权重、推理参数、外部依赖与处理流程的独立 SHA-256；程序另核两个适配器源码，但不代验所有外部权重。分别留存登记的 `PIN` 和实跑的 `SEAL`，替换全部占位符。自签证据不能证明真实来源。
- `PRIVATE` 是仓库外、已存在、跨实验不变的评测端私有目录。运行前独占所有请求。不得改名、换存储或改变子集复跑。中断、失败或未知保留键，不补题，可在存储根写 `STOP` 阻断后续签发。首帧和初态必须匹配资格版本，不得用不同渲染结果替换。
- 每局 280 拍，20 Hz、控制墙钟上限 120 秒，包含取像与推理往返；初始化、复位和独立回放另列或不进入控制墙钟。`wait_ns` 为实际阻塞，不是 `wall_minus_sim_ns`。`transport` 单列相机、交还、剩余预算以及由技能切回上层实写，**没有**在等待时继续推进仿真。

## 怎样读卡

`strict` 沿用 410：每次目标指端接触连续至少 3 拍，两次间至少 20 拍完全无触碰，三物保持支撑和原位，不互碰、不碰旁物，末 20 拍撤手。`inclusive` 在严格以外仅加 `limited_brush`：旁触总共 1–2 拍且仍满足指定目标、次数、连续时长、分离、支撑、无互碰、位移 ≤5 mm、转角 ≤5°、撤手、末窗在区。不因此宣称接触无害。宽松不补错触、少触或纯静止。

`matrix` 行为所问，列为实际严格完成的 A 一、A 两、B 一、B 两或无匹配。`both_counts` 同一目标两种次数都做对；`both_objects` 同一次数两个目标都做对；`all_four` 同起点四题都做对。`by_meaning`、`meanings_any`、`meanings_all` 区分至少一次与每个所测起点都成功。四次换判不计为新的实写次数。`rows` 可定位指端、接触时段、失支撑、旁触和撤手等过程问题。
