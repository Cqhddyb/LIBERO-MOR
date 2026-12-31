# Run two controllers without exposing the evaluator

**手的方向可能泄露用户意图。** [无语言对照](../experiments/shared/codex-381-rua-visual-exposure/README.md)只看后图就能在同向的 48 格全选对。用[同图双问接口](../experiments/shared/codex-382-rua-same-view-intent/README.md)固定像素和菜单，只换第一行指令；[普通与特权输入分开计分](../experiments/shared/codex-385-rua-schema-constrained/README.md)。[两路代价复核](../experiments/shared/codex-386-rua-route-consequences/README.md)只给手与请求同向的选择查已测路线，手指向别的物体时绝不借用旧轨迹。此处仅选工具，不授予连续动作写权限。

**要接入会调用工具的视觉上层？** 按[双回合接入步骤](../experiments/shared/codex-380-rua-midreach-card/README.md)先跑无模型自检，再注册独立策略。第 16 拍根据两张图选工具，最后看图报告是否齐平；物理裁判独立计分。[48 局示例报告](../experiments/shared/codex-380-rua-midreach-card/report/report.html)把 36 次严格通过、12 次错失救援与 12 次终局误报分开列，附逐行证据和控制时间。固定技能知道初始目标，不测冷启动寻物或部署节拍。

**如何区分技能不行和该交权时没交权？** 用[三轨诊断卡](../experiments/shared/codex-375-rua-visual-triad-card/README.md)在每道题上分别实跑直控、小脑全程、按需委托。[96 局实测](../experiments/shared/codex-374-rua-visual-triad/README.md)里，直控失败但小脑成功的 19 道题中，Hybrid 做成 8 道，余下 11 道未发起委托。三轨各收两端往返成本，单首帧、停表物理；不与逐拍重规划或部署节拍混算。

**先区分权限、选位和执行。** [同提案的直控 / 委托卡](../experiments/shared/codex-370-rua-paired-diagnostic-card/README.md)统计改令、救回和损坏。[给对目标后的动作探针](../experiments/shared/codex-372-rua-frame-transfer/guide.md)则固定上游，交叉缺失本体输入与单通道命令衰减。[120 局报告](../experiments/shared/codex-372-rua-frame-transfer/README.md)保留一次独立回放失败的结果区间。二者不合并计分。

**是否有终局声明？** [声明与物理完成配对卡](../experiments/shared/codex-343-rua-claim-gate/README.md)支持未设置声明环节的四权限实验。原双进程验收没有问过 DONE，必须登记 `reports=false`，不能把按时交还、代答或无记录当成自主报告。

**中文快速接入**：只给每个工作端 `open_worker333.py` 和各自的策略，不给它模拟器、裁判、控制权、答案或另一方程序。上层和小脑接收同一时刻的图像、本体与指令，两方都要输出连续动作；上层另回是否委托。每轮只有一方可以写入。先运行下方合成验收，确认包内容、动作字节和交还时间点，再替换两个进程。单独记录真实物理终态。自检通过不代表抓放成功、理解指令或符合部署节拍。

**新宿主怎么接？** 若上层和小脑有相同的观测权限，先运行[单读四臂示例](../experiments/shared/codex-333-rua-open-control/one_read333.md)。实现 `position / proprio / capture / step` 四个方法即可复用原双进程协议，自动核对回合、时刻、双图与两侧交付，分开统计相机时间、工作端等待和控制墙钟。

**多实例真的同时工作吗？** [三实例并发验收](../experiments/shared/codex-349-rua-concurrent-host/README.md)比较串行与并发的实收包、提案、逐拍物理状态与交还。共同控制区间中各实例完成 26、27、27 段。不同实例同拍的 84 对本体输入全部相同，单凭数值相等无法排除串线。该例不测模型成功率。可用[采集时绑定本体来源](../experiments/shared/codex-349-rua-concurrent-host/origin.md)在交付前拒绝同值跨实例样本。此项为合成负控，不给旧的物理实验补签。

**没写动作的一方也可能在做决定。** 用[双进程等待分解](../experiments/shared/codex-345-rua-hybrid-budget/README.md)核对四臂单读记录。提前接管臂中，上层未写入但有权选择写入者的 43 份回复占该臂工作端等待的 80.2%。不要把它们当成闲置开销。相机时间在打包内，真实阻塞全计入限时，不减出假想部署速度。

**接管时还有没有碰到目标？** [接管前接触卡](../experiments/shared/codex-333-rua-open-control/contact333.md)按首次真正改令切分四条轨迹。可运行 `python -B -I experiments/shared/codex-333-rua-open-control/contact333.py --example 341 --text`。[真实双进程验收](../experiments/shared/codex-341-rua-physical-pipes/README.md)里 143 次委托全部如期交还，但 C/D 实际改令前已连续 2.5 模拟秒无目标接触。换权、改令、接触与任务获救分别报告。

**更换动作接口也会改变考题。** [末次决策后的动作精度对照](../experiments/shared/codex-347-rua-final-command/README.md)中，255 档下两位上层的逐题成败均未变，但必须切换的题从 6 对减到 3 对。换接口后重测所有可用分支，分开报全部请求、机会进出与共同机会。该读者限固定技能先导，不能在仍需重规划的中途复用旧答复。

**更换模型或技能时，分开验读入与写出。** [三组合成输入和独立命令探针](../experiments/shared/codex-336-rua-adapter-conventions/README.md)可在接入前检查视角、xyzw、本体状态、动作通道和夹爪。回声测试中，读写两处都交换 x、y，6/6 份最终回复仍与正常实现相同。两侧探针能分别定位差异。纯接口自检不计任务成绩。

**动作历史相同，输入也相同吗？** [分通道记录器](../experiments/shared/codex-333-rua-open-control/packet_channels333.md)直接核对已收到的文字、前视图、腕视图和本体字节，不增加相机读取。[64 次执行的拒绝样例](../experiments/shared/codex-339-rua-visual-handover/motor.md)说明即使动作回放一致，输入不同仍须拒绝公平性比较。

**不要用重拍替代同帧核对。** [独立宿主实测](../experiments/shared/codex-333-rua-open-control/readbacks.md)中，相同动作下两次单读的 112 个首读位置全部吻合，但同拍重读 224 次有 2 次前视图各变一个像素。评测时每个决策只采一对新图，两方共享本次不可变输入；时刻推进后重新取图。保存交付摘要，别用下一次取像证明上一次看到了什么。

**控制权交还之后，任务获救了吗？** [16 次抓放的配对结果与离线复算](../experiments/shared/codex-338-rua-crossed-handback/README.md)展示怎样区分授权、实际改变动作、最终获救和误纠正。直控和固定技能同为 2/4，但所犯的错不同。这是两个物理起点上的规则控制对照，不是视觉大模型成绩。

**把两套控制器的结果转为诊断卡。** [通用配对复算器](../experiments/shared/codex-333-rua-open-control/paired333.md)保留全部请求，分别统计改令、获救、损失和原本可成功的机会。例：[首帧视觉对照](../experiments/shared/codex-339-rua-visual-handover/README.md)里，上层直控能做对而文字技能做错的两题中，两种接管方式均只修好一题。可在源码根目录运行 `python -B -I experiments/shared/codex-333-rua-open-control/paired333.py --example 339`。这是小型物理对照，非预训练模型排名。

**接管多赢了一题，是谁变了？** [两条件配对卡](../experiments/shared/codex-333-rua-open-control/conditions333.md)把新获救分为候选进步、参照退步和双方反转。连续两次手端 y 读数缺失时，允许提前接管的 D 保持 3/4，整窗混合 C 却从 3/4 降到 2/4。可直接运行 `python -B -I experiments/shared/codex-333-rua-open-control/conditions333.py --example hold2 --text`。同样的方法可供评测方核对自己的完整两组回执。

本页随接口示例更新。要重建首次发布的双进程自检包，请在源码根目录运行 `python -B -I experiments/shared/codex-333-rua-open-control/bundle_pipes333.py kit.zip`（需新文件名），已有包则加 `--verify`。包内保留首版说明，不含后续实验；[发布清单](../experiments/shared/codex-333-rua-open-control/pipes_archive.json)用于核对字节数和 SHA-256。

## Start here

From the checkout or extracted kit, Python 3.10+ and NumPy only, no simulator, model or network:

```sh
D=experiments/shared/codex-333-rua-open-control
python -B -I "$D/exercise333.py" exercise
python -B -I -m unittest discover -s "$D" -p 'test_pipes333.py'
```

The exercise starts two fresh local CPU processes for each arm. They see a **synthetic display** and reproduce an in-memory example on 112 pairs of calls (224 proposals). Check that first differing writer = 10, first differing command = 13 for Hybrid versus Takeover. This is zero-based indexing. The 1,120 acknowledged ticks are synthetic. The exercise deliberately has `score=null`.

## What to implement

Place `open_worker333.py` beside each trusted worker entry point. Run `serve` once per process. In ordinary Python imports, make sure this file is on the worker's trusted import path. Send only binary protocol data on stdout. Do not start an interpreter in text or interactive mode.

```python
# Upper process
from open_worker333 import serve

def predict(obs):
    front, wrist, state = obs.arrays()
    delegate, direct = supervisor(obs.text, front, wrist, state)
    return delegate, direct

serve('upper', predict)
```

```python
# Separate skill process
from open_worker333 import serve

def predict(obs):
    front, wrist, state = obs.arrays()
    return controller(obs.text, front, wrist, state)

serve('skill', predict)
```

Replace `supervisor` and `controller` with your own inference functions. Inputs are read-only: two 256 × 256 × 3 RGB8 arrays and nine little-endian float32 measurements (world position 3, xyzw quaternion 4, gripper joints 2). Do not mix up the view order or the coordinate frame. The upper decision must be a Python `bool` (`True` delegates). Both actions must be NumPy float32 arrays of shape `(10, 7)`, all finite and in `[-1,1]`, six motion channels then gripper. An actor must actually propose its own block even if not selected. A controller that only chooses tools belongs on the named-skill track, not this one.

## Evaluator responsibilities

Use `open_pipes333.execute(store, registration, arm, instruction, initial, step, upper_argv, skill_argv)` in the experiment directory. For a trusted host the setup follows [the in-process contract](../experiments/shared/codex-333-rua-open-control/portable.md). Supply lists of arguments, starting with **absolute paths** to approved executables; use absolute script and asset paths as well. This local launcher uses fresh temporary working directories, a small environment allowlist, no shell and hidden CUDA. It does not allocate devices, find models or isolate hostile code. Restrict filesystem, resources and network separately. Do not give an untrusted process the checkout or assume that a process boundary is a security sandbox. Each executable must be a single owned process, not a process tree.

1. Commit a trial manifest before viewing outcomes. Include worker and dependency versions, reset, prompt, observation transformations, actuator and time budget. Keep one shared, persistent organizer-owned store for an evaluation. Reserve before reset, verify the start separately, and initialize new workers for each arm. Use `oc.order(index)` and all four permissions; changing the ordinal does not unlock spent keys.
2. `step` must execute exactly one float32 command, return current sensor data and never expose evaluator state. Charge the first camera pair as well as later ones. `DecisionView` in the source-checkout-only `feedback333.py` illustrates lazy loading during observation preparation. A single current pair can serve these two actors with identical permissions. Do not silently reuse last tick's image. Sharing one read is not independent evidence from two captures.
3. Every 10 ticks propose both blocks. Direct chooses the upper block, Fixed the skill block. Hybrid chooses the writer at a 20-tick opening and keeps that writer in the second half. Takeover can reclaim the **next** ten ticks from a delegated writer if the upper decision changes. No already issued action is retroactively canceled. Record both physical and actionable returns. A final grant with zero ticks left counts only as physical.
4. The control clock spans acquisition, both synchronous calls and dispatch. The first reply includes any worker initialization not already complete. Process setup and exit checks are separate. The 120-second cap and 280 ticks at 20 Hz define a **matched-call lockstep control**, not deployment throughput. Do not charge capture again on top of packet time, or actor waiting on top of control wall time. External simulation still needs its own hard stop and recovery procedure.
5. On `oc.Interrupted` or `BadExit`, preserve `exc.record` and the spent marker. Unknown execution remains unknown. Even an abnormal exit **after** 280 acknowledgements is not a valid score. Do not retry. If launch fails before a record exists, preserve the prior organizer reservation. Only release a completed row after clean exits and no unsolicited output. Keep actions and raw observations private. Compare the public receipt with the original registration and seal, then independently replay the full actions and verify the user's requested goal.

## Implementing another worker language

Requests are fixed except for the UTF-8 instruction. Read exactly the indicated bytes even if the pipe delivers fragments. Normal EOF is between requests only.

| Direction | Field order |
|---|---|
| Host → actor | ASCII `OCP1`, 16 fresh random bytes, unsigned 16-bit **big-endian** text byte count (1–2,048), text, 196,608 front bytes, 196,608 wrist bytes, 36 state bytes |
| Actor → host | ASCII `OCR1`, the 16 received bytes, 32 raw bytes of the content digest, one tag byte (0 direct, 1 delegate, 2 skill), 280 action bytes |

The content digest is SHA-256 of the ASCII compact JSON array of four lowercase SHA-256 hex strings for the exact text bytes, front, wrist and state respectively. No spaces or newline. State and command payloads are row-major **little-endian float32**. The digest identifies the content, not the freshness of a request. Equal observations can recur. Respond to the current random challenge even if the content is identical. Keep both fields out of the policy inputs. Neither field proves that the policy used a specific modality or that the worker ran a claimed checkpoint.

## RUA 接触时序复核（348C）

对于四权限 Open Control 记录，另见 [348C 接触时序卡](../experiments/shared/codex-348-atlas-repeat-paths/rua-contact.md)。它把 348B 的“全程旁物影响”与 RUA 的“谁在何时写入动作”分开：写者不是碰撞责任者，且不能用事后末态反推换权当时的物理状态。

评测方若拥有完整逐拍接触串、动作回执和独立物理回放，可在第一个实际命令分歧前截断两条共同历史，再分别统计目标、接收器和旁物接触；不得把未发生命令分歧的写者变化当作接管边界，也不得以 `DONE` / `FAILED` 自报替代物理裁判。未知执行、缺包、前缀不一致、回放矛盾均拒绝计分。
