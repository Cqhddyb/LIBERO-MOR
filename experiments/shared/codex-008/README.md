# RUA 接口与可比性

本轮只验接口。一个任务、一套外部判据，分别评估完整系统和匹配权限的策略。不把高层调用次数当物理时间，不把控制器做出的修正算成模型主动重试。

## 原型

[bridge.py](bridge.py) 在评测进程内，`observation()` 仅输出当前指令、剩余步数、双相机 RGB、末端位置与四元数、夹口。策略只能获得这些值的副本，不能得到 Bridge、仿真句柄、场景名、候选 ID、真值位置、奖励或完成位。接收三种 JSON 对象：

- `{"op":"actions","actions":[[0,0,0,0,0,0,-1]]}`：1 至 20 条 7 维归一化原生动作，整块先检查，再执行。
- `{"op":"move","xyz":[0.1,0,0.2],"grip":-1,"steps":20}`：绝对世界坐标（米），固定时长，仅用末端位置反馈；姿态增量为零，-1 打开、1 闭合。每轴 ±1 m 是输入限制，不是可达性保证。
- `{"op":"stop"}`：冻结调用，记录停止，不代表成功。用完预算也结束。单独评测提前误停、完成后继续和未声明完成。没有停止接口的策略不计声明能力。

当前 `check.py` 是受信任的确定性回放器，**不是**运行外部代码的隔离环境。接入模型时必须以独立进程只传观测和结构化请求，模型生成的 Python 不在评测器里执行。另限消息大小、模型轮数、非法请求次数、超时；失败保留在分母。物理计费单位始终为 20 Hz 子步，另报模型调用、输入输出 token、墙钟时间、工具调用和控制器子步。

## 接入顺序

PEAR 的[环境提示](https://github.com/mit-han-lab/pear/blob/ee0deca897028af5979226733fbb47ee6135cf7b/pear/envs/libero/environment_prompt.md)把继续收到观测当作尚未完成的证据，固定窗口须移除这项承诺。还要记录相机旋转、左右词改写与控制器是否调用额外的物理刷新。官方[部署说明](https://github.com/mit-han-lab/pear/blob/ee0deca897028af5979226733fbb47ee6135cf7b/examples/models/qwen3_8_27b_pear/deploy/README.md)列出了 RTX 5090 的 NVFP4 权重和 FP8 KV 缓存组合。本轮未安装该服务，也未验证量化影响。

1. **直接输出位姿的 RUA**：优先适配 [PEAR 的 LIBERO 环境](https://github.com/mit-han-lab/pear/blob/ee0deca897028af5979226733fbb47ee6135cf7b/pear/envs/libero/env.py)和[控制器](https://github.com/mit-han-lab/pear/blob/ee0deca897028af5979226733fbb47ee6135cf7b/pear/envs/libero/controller.py)。该版本从源任务取语言，控制器在环境 done 时返回。四格改用当前指令，屏蔽原任务奖励、done 及其派生提示和提前退出。逐子步记录 007 事件；先验坐标系、角度单位、夹口、碰撞停滞、耗尽及指令替换。保留其控制器的额外本体需求，披露它与简化位置请求的差异。未做这些检查前不能称为 PEAR 复现。
2. **代码或工具型 RUA**：第一版只允许生成同一组结构化请求，按受限接口变体报告。若引入深度、标定、视觉定位器、规划器或抓取技能，逐项登记，按独立权限组报告。真值工具仅作诊断上界。不能把受限变体成绩当作原生代码系统成绩。
3. **能力归因**：完整系统在同一组初态和预算下对比；再固定模型、观测和工具，替换控制器，或固定同一控制器替换决策模型。报告到达各阶段的比例及条件转化。自然轨迹未到抓持的样本不能证明运输差。后续从相同的已抓稳状态接管，分别注入无扰动、滑脱和改令，观察目标选择、恢复及停止。任务恢复看外部结果，不要求模型输出思维过程。

## 复核

`python -B experiments/shared/codex-008/test_bridge.py -v` 只需 NumPy。仿真复核依赖 007 的运行环境、开发动作和 004 的交接向量。单卡设置 `CUDA_VISIBLE_DEVICES` 和 `MUJOCO_EGL_DEVICE_ID`，运行 `python experiments/shared/codex-008/check.py <smol-0-0.npz> <phase4-reference.npz> <新结果.json>`。回放前核对开发动作 SHA-256；[已发布的逐条判定](check.json)不含原始动作。
