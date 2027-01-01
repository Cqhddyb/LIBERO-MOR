# RUA：用自己的策略跑一次完整对照 / Direct & Hybrid quickstart

**先验证工具，再交策略。** 仓库根目录，Python 3.10+；这些命令只用标准库，不加载策略、不启动模拟器、不要求 GPU。Run these from the repository root. The first two audit physical transport controls. The third checks a real, previously measured supervisor without making any calls.

```sh
python -B -I -S scripts/vla_diag_rua.py example --text
python -B -I -S scripts/vla_diag_rua.py example pairs --text
python -B -I -S scripts/vla_diag_rua.py example live --text
```

第一条示例中 **0/4 严格，4/4 通过名义终态**，是预期结果：固定程序没有按要求触物。28 次委托均交还，只有 24 次交还时还有动作预算。168 次 RGB 请求只采 112 张，其余为同一拍复用。`--text` 给人读，省略时输出 JSON，`--out new.json` 另写完整原生报告，不覆盖已有文件。评分只核原件，不重发示例。

`example live` 只读复算[8B 在环接管](../experiments/shared/codex-413-rua-live-takeover/README.md)。32 局各有一次真实受限进度判断；正常严格 16/16，受阻严格 15/16，**可救的 15 条救回 15 条**，正常改坏 0/16。288 次技能交还后只有 32 次下一块由上层写入，其中 16 次是提前接管。位置读数本身就足以分开两种情况，不是视觉理解证明。`live` 不能用来 `freeze` 或 `run`；它是锁步现场数据的离线审计，也不是部署实时成绩。

**为什么还要测正常时会不会误接管？** [同一批决策点的传感器对照](../experiments/shared/codex-415-rua-live-sensor-controls/README.md)中，三图遮灰仍判对 32/32；图像不变但换成另一条件的读数，32/32 都跟随了错误数字。缺读数时一律重推：按实测后续查表，能救回 15/15，也会改坏 16/16。这里新增的是 96 次模型判断，不是新执行的机器人轨迹。

## 1. 选择问题 / Choose one panel

| 面板 | 同一复位下改变什么？ | 可评测规模 | 示例组 |
|---|---|---|---|
| `contacts` | 只换目标、指尖接触一次或两次；物体须留在原位 | 15 个起点 × 4 条指令，8 种语义 | `410-00` |
| `pairs` | 换要推的物体、对齐参照或先后次序 | 203 个起点 × 2 条指令，20 种语义 | `367-00`、`373-00`、`400-00`、`389-00` |

```sh
python -B -I -S scripts/vla_diag_rua.py list contacts
python -B -I -S scripts/vla_diag_rua.py list pairs
```

These are requests on four work surfaces, **not** room counts or extra training tasks. Submit whole groups. Never pool the two success rates. `pairs` 从 Git 证据重建；有[核过的 402 ZIP](../experiments/shared/codex-402-atlas-instruction-pairs/README.md)时可在命令后加 `--pairs-zip pairs.zip`。用户提供的压缩包不会作为代码运行。

## 2. 接策略 / Implement the policy

用同一套 `Policy` 文件。没有参数的构造函数、`reset(self)`、`predict(self, obs)`。一次直接给出一个动作块或将该块交给技能。只需直控时不指定 `--skill`。Do not import the simulator or read the evaluator's files. Only the current instruction, two camera frames and three proprioception fields are visible.

| 输入 / Input | 约定 / Contract |
|---|---|
| `instruction` | 当前指令字符串 |
| `agentview_image`, `robot0_eye_in_hand_image` | 同拍原始 RGB，`uint8[256,256,3]` |
| `robot0_eef_pos`, `robot0_eef_quat`, `robot0_gripper_qpos` | 世界位置、XYZW 四元数和夹爪本体；`float32[3]`、`[4]`、`[2]` |
| `predict` 返回 | `numpy.float32[H,7]` 连续 OSC，每个分量均在 `[-1,1]`，不自动裁切、不二值化。只有上层可返回 `None`，将本块交给独立技能 |

`1 ≤ H ≤ 20` 且整除 280。技能只在受委托的块上收到输入，和上层共享这一拍的观测，不另拍图。每块结束自动归还写权限。每题用新进程。自测前先读[策略实例与运行依赖](../experiments/shared/codex-403-atlas-paired-hybrid-host/README.md)。这是一套单臂连续动作协议，不直接接收全身关节目标。**仅运行可信适配器**：子进程不是恶意提交的安全沙箱。

## 3. 登记、执行、复算 / Freeze, run, score

```sh
python -B -I -S scripts/vla_diag_rua.py freeze contacts --group 410-00 --upper brain.py --skill motor.py --chunk 20 --config CONFIG --plan my-plan.json
python -B -I scripts/vla_diag_rua.py run --plan my-plan.json --pin PIN --upper brain.py --skill motor.py --store PRIVATE
python -B -I -S scripts/vla_diag_rua.py score --plan my-plan.json --pin PIN --evidence PRIVATE/batch-PIN/evidence.json --seal SEAL --out full.json --text
```

- 将 `CONFIG` 换为对权重、依赖、预处理与解码配置独立核验的 64 位小写 SHA-256。适配器另按源码核对。`PIN` 是 `freeze` 输出的承诺，`SEAL` 是 `run` 输出的完整证据摘要；均须另行保管。用 `pairs --group 400-00` 替换 `contacts --group 410-00` 即可切换问题，可重复 `--group` 或改为 `--all`。`run` 与 `score` 从登记识别面板，不接受混合协议。
- **Only `run` actuates.** 这一行不能加 `-S`。当前原生运行栈只验过本机 Windows Python 3.10.22、MuJoCo 3.4.0、robosuite 1.4.1、NumPy 1.24.3、bddl 1.0.1、GLFW 与仓库资源，策略工作进程隐藏 CUDA。初态与首帧不匹配即拒收，不得替换题库。示例上层禁止从本入口重新执行。
- `PRIVATE` 是仓库外已存在的永久评测目录。使用同一目录，执行前保留所有已用键。**Never retry an issued, interrupted or unknown trial**, even under a different subset, adapter name or store. 放置 `STOP` 文件可以阻断后续签发。未完整交付不可算零分或局部得分。`certified=false` 表明自签材料不能独立证明模型身份或仿真来源。

## 4. 看结果 / Read the card

- 先看 `strict / requests` 和 `all_in_group`（一组中的每条指令都做对）。再看[四联接触](../experiments/shared/codex-412-atlas-contact-hybrid-host/README.md)的 `nominal_only`、`both_counts`、`both_objects`、`limited_brush`，或[成对推移](../experiments/shared/codex-402-atlas-instruction-pairs/README.md)的 `opposite` 与分轴结果。两个裁判的宽松标准不同。
- `returned` 是交还次数，`actionable` 是还有预算的交还，`switch_to_direct` 是下一块确由上层写入。三者都不等于挽救任务。`captures` 是采样，`hits` 是复用；缓存命中本身不能证明提速。`wait_ns` 是上层与技能阻塞往返之和，`wall_minus_sim_ns` 可以为负。20 Hz 锁步不等于部署实时；初始化、复位与回放不在控制墙钟内。
- 如果模型仅选工具而不写连续动作，转到[受限工具与上层判断](vla_diag_rua_quickstart.md)。若要核查[超时、权限与自主声明](vla_diag_rua_fairness.md)，或[接已有 ASPIRE 接口](vla_diag_rua_quickstart.md#connect-the-official-plugin-separately)，请使用对应通路，不把传输验收当物理成功。

[兼容性测试与实验登记](../experiments/shared/2027-01-01-codex-414-rua-entry.md) · [统一命令](../scripts/vla_diag_rua.py)
