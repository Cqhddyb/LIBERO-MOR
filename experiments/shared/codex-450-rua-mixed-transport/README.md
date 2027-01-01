# RUA · 不同动作块长的物理接入

[登记](../2027-01-01-codex-450-rua-mixed-transport.md) · [命令行与评分](../../../scripts/vla_diag_rua_mixed_lift.py) · [实写层](../../../scripts/vla_diag_rua_mixed_runtime.py) · [提举判据](../codex-438-atlas-lift-return/README.md) · [六字段与时钟约定](../codex-439-rua-loaded-handback/README.md)

本机受信任的控制适配器，不是安全沙箱。实写使用 403 的 Windows CPU/GLFW 栈，注册、读已有结果只需 Python 3.10+ 标准库。每题两端各起一个隔离进程，`Policy.reset()` 一次，`predict(obs)` 输入原指令、同拍前视和腕视 RGB（首行在上）、末端 xyz、四元数 xyzw 和夹爪位置。返回完整 `float32[H,7]` 连续 OSC，上层可用 `None` 委托。技能只在被委托时收到输入，不默认为它补发错过的历史。每个动作块之后上层重新决策。长度各自 1–20，**最后一次仍返回整块**，只执行剩余拍数；尾部越界或无效也会拒收。夹爪与六轴都不由宿主重编码。

### 第三方使用

```sh
# 仅使用人工观测、进程和字节接收器；没有任务执行。需要 NumPy。
python -B -I scripts/vla_diag_rua_native_window.py --upper brain.py --direct-width 10 --skill motor.py --skill-width 12 --require-hybrid --text
python -B -I experiments/shared/codex-450-rua-mixed-transport/test450.py
# 查询原四联编号。下列字段为示例，不是签发许可。
python -B -I -S scripts/vla_diag_rua_lift.py list
S=scripts/vla_diag_rua_mixed_lift.py
python -B -I -S "$S" freeze --quartet 438-00 --upper brain.py --direct-width 10 --skill motor.py --skill-width 12 --config CONFIG --plan new.json
python -B -I -S "$S" preflight --upper brain.py --skill motor.py --plan new.json --pin PIN --store PRIVATE
# 仅对已获准、从未签发的整组在原私有账本执行一次：
python -B -I "$S" run --upper brain.py --skill motor.py --plan new.json --pin PIN --store PRIVATE
python -B -I -S "$S" score --plan new.json --pin PIN --evidence PRIVATE/batch-PIN/evidence.json --seal SEAL
```

`CONFIG` 是已冻结的策略配置摘要；若是一个外部文件，可用其字节 SHA-256 作配置，给 `preflight` 和 `run` 另外传 `--asset FILE`。其他依赖、权重、源码别名和旧请求由组织者核实。`PIN` 和 `SEAL` 分别来自登记与实写，须独立保管。仅直控省略技能及其宽度。每组四条，缺一不可。旧等宽试验的所有合法长度键都要查，持久键复用旧长度 1 的标识，换块长、换批次不会得到新键；**不能换账本或用旧程序补发**。任何不确定回执停止，不重试。运行前连续三次可用内存 >11 GiB；每次实写/回放前 >8 GiB、私盘 >20 GiB、无 STOP。

### 读数约定

按 `at`（从零起的物理偏移）与 `used` 重建实际发送区间，和每十拍一段的物理回放凭证分离。回放进程先核未公开的整块提案和逐拍命令，另起无渲染模拟重判状态、接触、目标和时钟。公开复算核对承诺和信号，不是重新执行。`transport.returned` 拆成 `redelegated`、`card.next_direct` 和 `terminal`；`actionable` 只指物理预算非空。`window` 只跟踪带载接手后的十个直控拍，重委托或终局不足十拍时标记截尾，无机会不是零失败。策略等待与相机计入锁步墙钟，不含进程冷启/独立回放；不把模拟推进时间加回墙钟，不是部署态 Pace。

### 组织者开发对照

[事前承诺](release.json)绑定同一起点四条原资格动作衍生的三个新版本，全部由模板按文字检索，前 144 拍技能、20 拍直控、116 拍技能。每组 4 条，不能合称 12 个任务或 3 个模型。三个版本都先将六轴相邻两拍替换成其均值；C 连续，Q 每拍独立舍入，E 传递上一拍舍入余差。Q/E 均为每轴 255 个对称码位，夹爪原样通过。编码发生在制作控制器时，不在宿主内。`peak_abs_prefix_error` 是指定动作轴相对 C 的累计指令偏差的最大绝对值，不是实际末端距离。

## 实测：编码误差变了，四条指令一条也没有改判

[三臂逐题表](report.json) · [C](C.json.gz) · [Q](Q.json.gz) · [E](E.json.gz) · [只读核验](read450.py) · [示教来源分层](../codex-451-rua-demonstration-scope/README.md)

| 技能版本 | 每条改变的六轴分量 / 1,680 | 每题最大累计指令偏差范围 | 严格 | 宽松 | 名义末窗 |
|---|---:|---:|---:|---:|---:|
| C 连续 | 0 | 0 | 4/4 | 4/4 | 4/4 |
| Q 每拍舍入 | 1,680 | 0.191769–0.279574 | 4/4 | 4/4 | 4/4 |
| E 同精度余差补偿 | 1,680 | 0.003929–0.003936 | 4/4 | 4/4 | 4/4 |

**检查三个层次。** 在控制器内编码时，Q/E 每条都改变了 280 × 6 个数。宿主传输时，三路实际交付的字节都和各自的提案前缀一致，夹爪、两端调度、初始输入包与所有物理预算匹配。实际抬升时，Q 相对 C 的峰值最大差 1.287 mm、E 最大差 0.350 mm；各路均在允许范围内完成。举例：奶油奶酪 12 cm 的 C/Q/E 峰值为 122.863 / 121.576 / 122.513 mm，均有效悬停 46 拍。**不能把输入里的数值变化直接算作失败，也不能用成功率打平证明接口等价。** 仅这组已知示教、开放环技能、归一化七维 OSC，非连续全身动作、真实上层模型或新场景测评。

- 12/12 条各 280 拍并独立回放。3,360 个实际物理拍含上层 240、技能 3,120，另有 48 个超预算尾拍被裁去。264 次交还中，240 次紧接着再委托，12 次预算已空；只有 12 次切到上层，且都带载，接手后十拍内未观察到高处失持。不能将 264 作为带载安全分母。
- 1,104 次双端图像请求中，576 次物理采样、528 次同拍缓存复用；没有无缓存计时臂，不能声称相应的时间加速。锁步模拟共 168 s，控制环墙钟共 66.057 s，其中策略 IPC 0.759 s、相机 11.792 s，不含进程启动和回放。Q 首条通过后容量检查停止，原件与[断点](frontier.json)逐字节承诺匹配，仅其余三条首次执行。之后单进程错峰，不能比较各臂速度。

```sh
# Python 3.10+ 标准库；未安装仿真器也可以执行。不会签发、实际回放或加载策略。
D=experiments/shared/codex-450-rua-mixed-transport
python -B -I -S "$D/read450.py"
python -B -I -S "$D/test_receipts450.py"
```

`read450.py` 核验发布摘要、角色配对、测量和回放承诺、接手窗口与动作摘要，并从物体坐标逐条重算峰值。源动作和未裁剪提案不公开；改变的分量数和累计偏差由冻结的原始控制清单给出，不能仅凭摘要反推出命令。`transport450.py` 与 `queue450.py` 含组织者签发操作，**勿以这些入口重跑归档**。
