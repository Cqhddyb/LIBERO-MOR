# 同图换指令：接入自己的连续控制策略 / Paired Direct & Hybrid

[预登记](../2027-01-01-codex-403-atlas-paired-hybrid-host.md) · [402 的任务与裁判](../codex-402-atlas-instruction-pairs/README.md) · [登记、运行和评分](../../../scripts/vla_diag_pair_host.py) · [仿真测量](../../../scripts/vla_diag_pair_runtime.py) · [策略进程](../../../scripts/vla_diag_pair_worker.py)

**现在只需要实现策略，不需要自己写复位、渲染、接触裁判或回放。** 两道相反指令分别从同一经验证的起点开始。先选一对：`367-00`（动谁）、`373-00`（有近处干扰物时动谁）、`400-00`（对齐谁）、`389-00`（谁先动）。这不是 Core、原生模型排名或真实部署态 Pace。只提交子集时每对必须完整，不能因为其中一侧成功就只交这一侧。

## 1. 策略只实现两个方法

在新 Python 文件中定义 `Policy`，无参构造，`reset(self)` 重置内部状态，`predict(self, obs)` 返回 `[H,7]` 的 **NumPy float32 数组**，各分量必须在 `[-1,1]`。不接受扁平列表、超限后自动裁切、填充或二值化夹爪。`H` 在 1–20 且整除 280。可以从 `H=10` 开始。直接控制只需一个文件。若提供第二个文件，上层可以返回 `None`，由技能进程在**同拍相同观测**上生成整个块。技能不能再委托。块结束由宿主收回写权限；有预算时下一次仍问上层。技能仅看到被委托时的观测。两端每道题各启动新进程，不跨题传历史。

| `obs` 键 | 数据 |
|---|---|
| `instruction` | 当前用户指令字符串，无第二道题 |
| `agentview_image`, `robot0_eye_in_hand_image` | 各 `uint8[256,256,3]`，原始 MuJoCo Renderer RGB |
| `robot0_eef_pos`, `robot0_eef_quat`, `robot0_gripper_qpos` | `float32[3]` 世界坐标、`[4]` 原生 XYZW、`[2]` 夹爪读数 |

见 [间隔委托示例](probe_upper.py) 和 [连续技能示例](probe_skill.py)，两者用 `H=20`，故意不解题。只读取公开观测，禁止直接加载环境、预存题库或读取裁判文件。**只运行经过审核的本地适配器。** 管道只传允许的观测和动作；独立进程、临时工作目录及环境变量筛选不是对恶意程序的安全沙箱。陌生提交须在外部做系统级隔离。此版本与宿主共用解释器，只提供本机 CPU 模式。

## 2. 冻结、执行和独立复算

在仓库根目录执行。构建、登记及评分只需要 Python 3.10+ 标准库。实际运行沿用资格组的 Windows Python 3.10.22，MuJoCo 3.4.0、robosuite 1.4.1、NumPy 1.24.3、bddl 1.0.1、GLFW 和仓库 LIBERO 资源。不同渲染栈若不满足初帧逐字节相等，拒绝评测；不能把新图片的摘要替换入目录。

```sh
python -B -I -S experiments/shared/codex-402-atlas-instruction-pairs/bundle402.py --build pairs.zip
python -B -I experiments/shared/codex-403-atlas-paired-hybrid-host/test403.py pairs.zip
python -B -I -S scripts/vla_diag_pair_host.py pairs.zip freeze --upper brain.py --skill motor.py --chunk 10 --config CONFIG --pair 400-00 --plan study.json
python -B -I scripts/vla_diag_pair_host.py pairs.zip run --upper brain.py --skill motor.py --plan study.json --pin PIN --store PRIVATE
python -B -I -S scripts/vla_diag_pair_host.py pairs.zip score --plan study.json --pin PIN --evidence PRIVATE/batch-PIN/evidence.json --seal SEAL
```

- `CONFIG` 是你独立核对的权重、预处理、随机性和运行配置承诺（64 位小写 SHA-256）。适配器源码另由程序按 LF 归一核对；工具不自动检查外部权重。直接控制在两行同时去掉 `--skill motor.py`。重复 `--pair` 选多对；全量须显式 `--all`。
- `PIN` 是 `freeze` 输出的计划摘要。执行前单独保管它、402 的 `commitment` 和登记文件。`PRIVATE` 是**仓库外、已存在、由组织者长期保管且跨实验共用**的目录。不要通过更换目录、配置名、子集、重置种子等方式重测。每次写入前独占任务键，**已用、超时、失败或不确定一律不重试**。在目录下放 `STOP` 阻止继续签发。若中止则保留该目录，不出整组分数。
- `SEAL` 是执行端输出的完整证据摘要，交独立审计方核实后保管；评分只读取和核对，不执行策略或解压运行外来文件。可将 `receipts.json` 单独交给原版 402 的 `score`，参数分别为 `registration.actor`、`commitment` 和执行端给出的 `ledger` 摘要。`certified=false`：自签不能证明物理来源。

## 3. 读结果

`report.axes` 按三类对照分别给出严格、末窗、低影响、同做一侧和双向完成。`report.rows` 给出每条轨迹按两种要求重判的结果，反向重判不增加执行分母。`transport` 给出实写拍数、委托、交还、交还后还有余量的次数、相机读取与真正采样、独立回放及耗时。控制总墙钟等于上层往返、技能往返、相机服务和其余控制耗时之和。首拍两视角和前视分割计入相机服务；读取次数只统计 RGB，分割不交给策略。复位、进程初始化、渲染器构造以及独立回放不计入控制墙钟。等待是实际阻塞往返，不等于墙钟减模拟时间。20 Hz 是锁步模拟；模型思考时没有继续推进物理。不得与实时轨道混排。

## 4. 无需模型复核本次实测

```sh
python -B -I -S experiments/shared/codex-403-atlas-paired-hybrid-host/check403.py pairs.zip
```

该命令读取[首对](pilot.json.gz)和[其余三对](others.json.gz)。原生 MuJoCo 实测 4 对、8 局，全程 2,800 拍，8/8 新进程无图回放确认状态、接触和信号。两端对每条指令交替提交不同的非零七维命令。140 个块中直接 70 个；委托 70 个全部交还，其中 62 次仍可行动，8 次恰好用完预算。相机 420 次 RGB 请求中，280 次采样，140 次复用。控制墙钟合计 48.367 秒，内含上层和技能两端往返 0.307 秒，相机 4.878 秒；模拟 140 秒。**不能据此推算缓存加速比**，没有未缓存计时对照。

这是一个不读指令的接口负对照：同对两个方向收到不同指令，实写动作和每拍状态完全相同。四对均未对齐，严格/反向均 0/8；`policy_score=null`。本页不将交还率当作任务成功率。
