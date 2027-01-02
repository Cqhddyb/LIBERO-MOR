# RUA：用自己的策略跑一次完整对照 / Direct & Hybrid quickstart

**第一次接入？** [登记自己的连续动作策略](../experiments/shared/codex-477-rua-carry-entry/README.md#submit-once) · [对比自己的两条控制路径](../experiments/shared/codex-479-rua-matched-delivery/README.md) · [只会选工具的上层代理](vla_diag_rua_quickstart.md)。下面的 `example` 都在仓库根目录运行，只读公开证据，不发仿真、不调用模型。

**已经收到交还确认，为什么还在推？** `python -B -I -S scripts/vla_diag_rua.py example revocation --text`。[撤权后旧动作检查](../experiments/shared/codex-499-rua-drawer-revocation/README.md)里，8→4 cm 改令同在第 148 拍接管，清空后等待 6/6，继续旧动作 0/6；反方向连立即接管也未通过。用 `revocation-audit window.json --sha256 SAVED_FILE_SHA256` 核自己的接收端，不从确认时间或末态推断队列已清空。

**终点相同，怎么验证小脑执行了指定行程？** `python -B -I -S scripts/vla_diag_drawer_kit.py example --text`。[抽屉往返包](../experiments/shared/codex-498-atlas-drawer-excursion/README.md)提供四个工作面上的 6 对 4/8 cm 请求。先登记 Direct 或 Hybrid，逐拍交回可信宿主的实测信号，分别核对停留、撤手、复原后失守、旁物和双向达标。示范不是代理成绩，这个离线入口也不认证控制权。

**先验收物理裁判，再跑新代理。** `python -B -I -S scripts/vla_diag_rua.py example request-judge --text`。在[最新要求与交还标签自测](../experiments/shared/codex-488-rua-request-judge/README.md)中，只认原任务的裁判和正确裁判都接受 80/400，前者却各错收、漏收 40 个。用 `judge-export` 导出、`judge-score` 核对自己的裁判，检查改令、最后写入者、自报完成与末十拍边界。仅限评测器使用；不是策略输入，也不是模型成绩。

**裁判是不是报早了？** `python -B -I -S scripts/vla_diag_rua.py example path-judge --text`。[14 条机械臂轨迹的逐拍裁判自测](../experiments/shared/codex-490-rua-path-judge/README.md)里，只看当帧的终局判断全部正确，却把 10 条成功都提前了 450 ms。另有一条白杯入炉和关门分别发生过，但从未同时成立。用 `judge-export --motion` 与 `judge-score --motion` 核对自己的严格、宽松和旁杯持续偏转信号；不改变原模型分数。

**每次都按时交还，块内证据会丢吗？** `python -B -I -S scripts/vla_diag_rua.py example return-sampling --text`。在[22 条已有 MolmoAct2 双技能执行](../experiments/shared/codex-491-rua-return-sampling/README.md)里，只读每十拍的末拍会漏掉 77 段首物局部失效中的 38 段，其中 30 段仅一两拍。可以保留原委托节奏，裁判端逐拍采集，交还时按物件用 4 字节打包这十拍的三位局部事件。该字段不发给策略。

**先核对小脑发出的动作和执行端实收的动作。** `python -B -I -S scripts/vla_diag_rua.py wire-check sent.bin received.bin --first 125 --stop 195 --width 10 --require-native` 对两个独立采集的 `[T,7]` 小端 float32 文件逐位检查。把窗口换成自己的完整块。`example carry-wire --text` 展示[16 份原始示教上的接口负控](../experiments/shared/codex-493-rua-carry-interface-factorial/README.md)：即使十拍合计基本不变，块内也有 454 个 XY 标量变号。属于内存传输对照，不是物理掉分。

**换接口后，上层还有同样的补救机会吗？** 用 `example carry-interface --text` 核对[未受阻技能](../experiments/shared/codex-493-rua-carry-interface-factorial/README.md)，再用 `example delegation-headroom --text` 看[受阻后的动作选择](../experiments/shared/codex-494-rua-delegation-headroom/README.md)。每种接口下，名义末窗接受所有分支；过程裁判则要求轻丢继续、重丢补偿。恒选任一动作都是 16/32，同题两种扰动都成功却是 0/16。三种接口改动都改变了交还时的进度，但没有改变可行选择。这是固定技能的物理对照，不是上层得分。用 [`handoff-audit` 核对自己的两种接口](../experiments/shared/codex-494-rua-delegation-headroom/portable.md)，先把未执行的分支和真正的失败区分开。

**切到 Hybrid，先看接口有没有改掉策略行为。** `python -B -I -S scripts/vla_diag_rua.py example crossed-carry --text`。[同一控制器的 16 对实测](../experiments/shared/codex-478-rua-crossed-carry/README.md)里，Hybrid 多请求 448 张图，但都复用同拍缓存。两路的观测和实写动作均一致。四个起点都选对了物品布局，16 题却没有一题形成稳定夹持。只看原生区域末窗会接受其中 12 题。224 次交还中只有 16 次真的转为直写，没有带载机会，不能用这组数据证明带载接手安全。

**同样 50%，为什么接管行为完全相反？** `python -B -I -S scripts/vla_diag_rua.py example carry-supervisors --text`。两个真实上层对同一进度的两种互补问法都答真，于是一种问法下从不补偿，另一种下救回 16 次也误伤 16 次。两种丢拍量、两种说法同时过关的指令均为 0/16。按各自的实测往返则都错过了写入窗口。这是离线查表，不是在线成功率。[原观测的 `supervisor-score`](../experiments/shared/codex-485-rua-carry-supervisors/README.md#which-input-do-you-have) · [在你自己的任务上比较两个上层，只需两个 Python 文件](../experiments/shared/codex-485-rua-carry-supervisors/portable.md)。

**能救没救、越补越坏，还是来不及了？** `python -B -I -S scripts/vla_diag_rua.py example recovery-clock --text`。[逐拍完整对照、`clock-score` 与自有任务计分](../experiments/shared/codex-484-rua-recovery-clock/README.md)。固定 100 ms 时，新图工具过 21/32；11 次失败分成 4 次漏补、4 次误补和 3 次已无可行选择。150 ms 时仍有 5 拍能改令，却已经救不回任何重度丢失。这里查的是固定技能的模拟时间窗，非模型在线测速。下方 483 的 `patch-score` 保留原缺档拒判。

**回复还在授权窗内，补偿一定有用吗？** `python -B -I -S scripts/vla_diag_rua.py example partial-patch --text`。[实写、复算和第三方 `patch-score`](../experiments/shared/codex-483-rua-useful-takeover/README.md)。总是补偿时，等 1 拍救回 16 条、改坏 16 条；等 4 或 7 拍仍然改了动作，但严格结果都没变。三档总分都是 16/32。原 2B 实测往返则全过期，不能把后备动作得分算给上层。

**切换控制权时，当前图真的来自当前拍吗？** `python -B -I -S scripts/vla_diag_rua.py example camera-age --text`。[相机读取示例、来源检查和外部答卷](../experiments/shared/codex-481-rua-camera-age/README.md)。故意让前视回退 21 拍、保留当前腕视，独立 RGB 工具查表严格通过从 24/32 降为 16/32；2B 的两种问法各保持 16/32，却分别从不补偿和总是补偿。错拍应在宿主侧拒绝，不能靠模型分数不变来验收缓存。这里没有新增物理或在线成绩。

**整局省时，策略就更快吗？** `python -B -I -S scripts/vla_diag_rua.py compare --cost --example --text`。在 16 对输入、实写和物理信号均相同的执行里，9 对是 Hybrid 调用等待更久，控制墙钟却更短。额外 448 次相机请求全复用了同拍数据。用[自己的两份记录](../experiments/shared/codex-496-rua-paired-cost/README.md)拆开上层、小脑、相机和宿主其余开销，核对交还后的下一次调用。不将锁步总耗时当作部署节拍成绩。

**交还后第一拍还抓着，半秒内掉了吗？** `python -B -I -S scripts/vla_diag_rua.py compare --switch-window --example --text`。拿自己的两份 `lift` 或两份 `carry` 记录做[同一时点的带载检查](../experiments/shared/codex-480-rua-loaded-carry-fidelity/README.md#apply-the-switch-check-to-your-own-pair)。已有提举对照在接手后第 3–5 拍才出现失持，单看第一拍会漏掉 4/4 次。空手不算带载，后续再次委托或时间不足不算安全通过。

**上层根据画面补偿，还是跟着问法走？** `python -B -I -S scripts/vla_diag_rua.py example carry-compensation --text`。在[带载平移不足对照](../experiments/shared/codex-476-rua-carry-compensation/README.md)中，2B 上层的两种问法都只通过 16/32 个现场。换成互补问法，32/32 次改令；固定问法改变实际位移，两个版本各 0/16 次改令。64 次 CPU 调用均未赶上 350 ms。这里是离线选择两条已实写的分支，不计在线接管得分。

**换了写入方，动作也变了吗？** `python -B -I -S scripts/vla_diag_rua.py compare --example --text`。拿自己的两份 `lift` 或两份 `carry` 记录做[交付对照](../experiments/shared/codex-479-rua-matched-delivery/README.md)，分开检查观测、六轴、夹爪、接触和结果第一次不同的位置。示例中同样在第 150 拍后改为开夹爪，空手组两路都没完成，带载组则从 4/4 降至 0/4。两组起点不同，不能把它当成只改变负载的实验。

**搬回原处就算完成吗？** `python -B -I -S scripts/vla_diag_rua.py example carry --text`。在 16 个同起点四指令对照中，所有 96 条控制都过了原终态，过程裁判只接受 64 条按要求运送的执行。另 32 条只垂直举放或不动。这里验证的是裁判，不是模型表现。用 `list carry` 查看题目，按[第三方 Direct / Hybrid 接入示例](../experiments/shared/codex-477-rua-carry-entry/README.md)登记自有策略，逐项查看搬运方向、交还、带载接管、重抓和失守。

**总分一样，上层到底帮了忙还是添了乱？** `python -B -I -S scripts/vla_diag_rua.py example answer-credit --text`。[2B、8B 贡献卡与第三方答卷入口](../experiments/shared/codex-474-rua-answer-credit/README.md)。在停表且后备保持上一拍夹爪的对照中，8B 和沉默都通过 32/64 个问法格，实际却一边救回 32 格，另一边损害 32 格。64 格来自 16 条指令的重复测量，不是 64 次新增执行。查表没有精确对应的物理证据时不补分。

**成功是谁的贡献？** `python -B -I -S scripts/vla_diag_rua.py example expiring-authority --text`。[让上层保持沉默，再逐题比较](../experiments/shared/codex-473-rua-expiring-authority/README.md)。固定示教继续执行时，原往返下 32/32 个决策点对应的任务都严格通过，但上层 0/32 赶上授权窗口。分别列出可接管、实际改令、物理变化、相对沉默救回或损害。另见[两套答卷和真实时钟](../experiments/shared/codex-474-rua-answer-credit/README.md)。

**回答来不及执行，还是执行了也没完成？** `python -B -I -S scripts/vla_diag_rua.py example release-deadline --text`。[带载交还时限对照和自己的计时/实收核查](../experiments/shared/codex-472-rua-release-deadline/README.md)在两支上扣除相同往返时间：近支撑时 16 对均无法下发，高位时 16 对都改变了物理过程，但没有一对改变严格成败。两类都不能记作选择错误。这是固定后缀干预，不是在线速度榜。

**交还之后，目标物什么时候才有反应？** [逐拍看换权、改令与任务效果](../experiments/shared/codex-467-rua-handover-effect/README.md)。在既有 8B 在环实验中，执行端半增益时 160 次技能交还全部正常，16 个可救机会却都没有提前接管。单看交还率会漏掉这一点。运行 `python -B -I -S scripts/vla_diag_rua.py example handover --text` 查看完整诊断；已有本地三支执行记录可用 [handover-score](../experiments/shared/codex-467-rua-handover-effect/README.md#handover-score)。

**只看终态，会错过哪一步？** `python -B -I -S scripts/vla_diag_rua.py example lift --text`。任意合格 `lift` 提交通过原 `score` 入口自动附带[目标夹持、悬停、降回与归位过程卡](../experiments/shared/codex-471-rua-lift-progress/README.md)，分开显示全体成功率和逐关条件通过率。省略 `--text` 取得 `progress.rows`；原 `--out` 报告不变。

**交还次数相同，动作就相同吗？** `python -B -I scripts/vla_diag_rua.py example block-time --text`（需要 NumPy）。[五条原生命令 × 四种块内时序](../experiments/shared/codex-470-rua-block-time-fidelity/README.md)中，只压平预定委托段，名义末窗从 2/5 变为 4/5，新通过的两条都没抓住目标。严格和宽松都仍为 0/5。用 `--mode native --received` 独立核对自己接口的实收七维动作，不以均值或交还计数代替逐拍核查。

**如何判断接手的是策略还是回退控制？** `python -B -I scripts/vla_diag_rua.py example origin --text`（需要 NumPy）。[八拍动作来源审计和 `origin-score`](../experiments/shared/codex-469-rua-action-origin/README.md)分开记录委托位、直控与技能提案、实际写入。合成例中一次技能回退对应四次交付、三次实写；另一次只交付未实写。没有分支记录就报告未知，不从七维动作推测来源。

**在发第一张票之前**，请先做[四环境容量检查](../experiments/shared/codex-466-rua-world-capacity/README.md)。单环境启动通过不代表四环境能同时运行。资源中止单独出收据，没有任务分。

**如何公平比较直控、技能、整窗委托和提前接手？** [八拍同步四权限接入与复算](../experiments/shared/codex-464-rua-matched-live-fanout/README.md)用四个独立环境、相同的观测权限和双端提案，分别看交还、换权、改令及物理获救。可运行 `python -B -I experiments/shared/codex-464-rua-matched-live-fanout/exercise464.py`（需要 NumPy）。示例只做合成验收，不是模型分数。

[打开离线诊断页](../experiments/shared/codex-418-rua-fairness-report/report.html) · [核验页面和四份来源](../experiments/shared/codex-418-rua-fairness-report/README.md) · [工作面迁移](../experiments/shared/codex-417-rua-surface-transfer/README.md)

**先验证工具，再交策略。** 仓库根目录，Python 3.10+；这些命令只用标准库，不加载策略、不启动模拟器、不要求 GPU。All twelve commands are read-only. Use `lift` for loaded hand-backs, `live` for in-loop results, `sensors` for offline decisions and `gain` for command delivery.

```sh
python -B -I -S scripts/vla_diag_rua.py example --text
python -B -I -S scripts/vla_diag_rua.py example pairs --text
python -B -I -S scripts/vla_diag_rua.py example live --text
python -B -I -S scripts/vla_diag_rua.py example sensors --text
python -B -I -S scripts/vla_diag_rua.py example fidelity --text
python -B -I -S scripts/vla_diag_rua.py example gain --text
python -B -I -S scripts/vla_diag_rua.py example recovery --text
python -B -I -S scripts/vla_diag_rua.py example forecast --text
python -B -I -S scripts/vla_diag_rua.py example lift --text
python -B -I -S scripts/vla_diag_rua.py example claims --text
python -B -I -S scripts/vla_diag_rua.py example release --text
python -B -I -S scripts/vla_diag_rua.py example tool --text
```

第一条示例中 **0/4 严格，4/4 通过名义终态**，是预期结果：固定程序没有按要求触物。28 次委托均交还，只有 24 次交还时还有动作预算。168 次 RGB 请求只采 112 张，其余为同一拍复用。`--text` 给人读，省略时输出 JSON，`--out new.json` 另写完整原生报告，不覆盖已有文件。评分只核原件，不重发示例。

`example live` 只读复算[8B 在环接管](../experiments/shared/codex-413-rua-live-takeover/README.md)。32 局各有一次真实受限进度判断；正常严格 16/16，受阻严格 15/16，**可救的 15 条救回 15 条**，正常改坏 0/16。288 次技能交还后只有 32 次下一块由上层写入，其中 16 次是提前接管。位置读数本身就足以分开两种情况，不是视觉理解证明。`live` 不能用来 `freeze` 或 `run`；它是锁步现场数据的离线审计，也不是部署实时成绩。

**为什么还要测正常时会不会误接管？** [同一批决策点的传感器对照](../experiments/shared/codex-415-rua-live-sensor-controls/README.md)中，三图遮灰仍判对 32/32；图像不变但换成另一条件的读数，32/32 都跟随了错误数字。缺读数时一律重推：按实测后续查表，能救回 15/15，也会改坏 16/16。这里新增的是 96 次模型判断，不是新执行的机器人轨迹。

**委托交还了，下一拍真的由大脑写入吗？** `example fidelity --text` 用[两条已实测的 OpenVLA-OFT 指令](../experiments/shared/codex-462-rua-native-pair-fidelity/README.md)检查 560 拍完整传输。全委托 140 次交还，138 次又委托，2 次已经到终局，转直控 **0** 次；固定交替只交还 70 次，却有 **70** 次转直控。三路每条都与原生动作逐字节一致，源画面读取也一样。这里用已记录输入查表，不是 3 个策略、6 局新仿真或自动恢复。用 `python -B -I scripts/vla_diag_rua_stream_audit.py --demo --text` 在人工数据上实跑本机传输（需 NumPy）；[自有动作流接入说明](../experiments/shared/codex-462-rua-native-pair-fidelity/README.md#use-a-different-recorded-motor)。

`example gain` 核对[同一控制器的直控与委托](../experiments/shared/codex-416-rua-translation-gain/README.md)。中间 40 拍平移减半后，两路都从严格 16/16 降至 0/16；公平性的依据不是两路同分，而是每条匹配请求的观测、提案、实写、物理状态和接触记录都一致。这是首帧选动作的控制器，不是 `live` 的 8B 上层。用自己的策略测同样的扰动见第 5 节。

**交还成功，但上层救回来了吗？** `example recovery --text` 复算[部分执行的现场接管](../experiments/shared/codex-460-rua-recovery-dose/README.md)。同一 8B 在末端平移减半的 16 局中，160 次委托均正常交还，却没有一次提前纠正，严格 0/16；同一决策点实测长纠正能救回 16/16，却会改坏 16/16 正常指令。只看接口是否交还、或只测受扰条件，都会漏判。`live` 的完全停滞在技能端注入，两组不能当成只改强度的响应曲线。用 `--out recovery.json` 保存逐题与时钟证据；[自己的分支清单和诊断规则](../experiments/shared/codex-460-rua-recovery-dose/README.md#score-another-controllers-recovery-choices)将「能救却选错」「菜单外才有解」「已测动作均无解」分开，不把未测计成失败。

**总分一样，接管理由也一样吗？** `example forecast --text` 复算[进展描述与继续执行的判断](../experiments/shared/codex-461-rua-progress-sufficiency/README.md)。同一 32 个交还现场，四种问法的严格查表分都是 16/32。然而「按原计划继续就够了」和「按原计划继续还不够」均获 32 次肯定。按预先规定的正反映射，前者正常误伤、受扰救回各 0/16，后者各 16/16；动作翻转 32/32。这是 32 个已归档回答与 96 个新离线回答，对照已有实测分支，**不是**新跑 128 局。用 `forecast-score --ledger answers.json --actor ACTOR_SHA256 --seal ANSWERS_SHA256 --text` 复算[自有上层的完整答卷](../experiments/shared/codex-461-rua-progress-sufficiency/README.md#score-a-different-supervisor)。必须自答 128 题，不继承示例模型的回答。没有匹配原图只能复算或做合成接线测试，不可给新模型计实验分。两个命令均不执行策略。

**代理说完成，就算成功吗？** `example claims --text` 复算[独立裁判与主动申报](../experiments/shared/codex-343-rua-claim-gate/README.md)。按用户最后的要求判物理成功，另列代理是否主动报 `DONE`、有几次错报、有几次实际完成却说失败。32 条相同要求里，2B 与 8B 的严格完成为 12 与 15，若再要求主动确认就变为 12 与 4。只有 10 对终局问题与画面相同；2B 选已测分支，8B 为在环记录。**不要按这两个数字替代理排名。** 技能交还不是 `DONE`。对自有策略请用链接中的独立 `plan / records` 协议，若未给申报机会记 `reports=false`，不计为零误报。

**技能交还后，上层看懂了何时松手吗？** `example release --text` 对[同一组 128 个视觉问题](../experiments/shared/codex-452-rua-paired-release/README.md)按整包与输入词元配对。2B 和 8B 在同拍问题上判对 31/64 与 32/64，但只改陈述方向，控制选择分别改变 61/64 与 0/64。两端均为 0/16 条请求能在两个时刻、两种说法下都答对。这里的 `true` 不等于保持或 `DONE`，`prior strict` 只查两个现成物理分支，异时相机冲突不评分。用 `--out new.json` 保存两份完整原生报告与两段收据摘要。`release`、`claims` 仅供只读复算，不能送入 `freeze` 或 `run`。

### 工具本身有效，代理就能用好吗？ / When does a readout change the action?

`example tool --text` 拆开[工具与策略](../experiments/shared/codex-454-rua-rgb-tool/README.md)。单看工具，去掉受测工作面再标定的 RGB 变化量能判对 31/32 个交还时刻。对同一 2B，每个时刻各问两次，接入同拍读数后从 31/64 变为 34/64；只换成另一时刻的读数则是 32/64。工具建议相反的 60 对里，代理改变动作 4 次。**不要把错配跌幅小直接解释成鲁棒。** 这里没有重跑物理或测量自主选工具的能力。

**用已核收的答卷复算**（仓库根目录，标准库，只读）。以下示例完整保留原策略身份、计划与封条：

```sh
python -B -I -S scripts/vla_diag_rua.py tool-score --ledger experiments/shared/codex-454-rua-rgb-tool/ledger.json --actor 3514a2402a8992e927139586491cb542b9be6602ce04e61dd49342636a989fdb --seal 27e669a569216949cead8c52bba8fdcbcc0a9867da66401f7b6cc9f267a157f3 --text
```

**换自己的上层**：由有权访问匹配观测的评测方按链接协议独立登记、交付 128 个问题并保管身份与封条。工具只读 JSON，不执行策略；不传图片、轨迹或模型代码。把上面三项值替换为自己的答卷路径、策略摘要与答卷摘要。答卷只含 `plan`（`dfbeea703bc63cd69efc8871fd1de82b009a52a1553c14f1cd44f69831358347`）、`actor`（独立承诺的 64 位小写十六进制身份）、`answers`（128 个头摘要 → JSON 布尔值）。`seal` 是这个对象的规范 JSON 的 SHA-256（`sort_keys=True, separators=(',',':'), ensure_ascii=True`，不含末尾换行），不得写入答卷再自证。相同身份更换答案、漏项和重复字段均拒收。

新策略的摘要不显示历史 `unaided` 或跨策略增益；`--out` 写完整原生复算报告，若 `same_actor=false`，其中 `unaided` 仅是标明来源的 452 参考，不属于提交者，`add_tool=null`。核对摘要不等于认证策略。没有获准原图也可以跑公开示例，但不能据此生成新的真实策略成绩。

### 小脑提议继续，大脑该批准还是接手？ / Approve or veto

```sh
python -B -I -S scripts/vla_diag_rua_skill_veto.py example
```

[交还提案对照](../experiments/shared/codex-458-rua-skill-veto/README.md)在同一张现场画面上分别给保持和打开两种提案。**恒批准和恒否决都能得到 32/64，但前者既不救回也不改坏，后者把两者都做满。** 所以看 `rescued / rescuable` 的同时也要看 `harmed / at_risk`。再看 `both_proposals`（同现场两提案均选对）和 `all_four`（同一指令两时刻均做到）。2B 上层无建议时救回 15/32、改坏 16/32，四格全过 0/16。只加前视工具的动作建议后为 12/32、16/32、0/16。这是 32 个现场的离线判断，严格结果来自已有两条实测后续，不是新仿真或自主技能调用。用 `--full` 看每个决定，换策略用上述链接的 `score` 协议。

## 1. 选择问题 / Choose one panel

| 面板 | 同一复位下改变什么？ | 可评测规模 | 示例组 |
|---|---|---|---|
| `contacts` | 只换目标、指尖接触一次或两次；物体须留在原位 | 15 个起点 × 4 条指令，8 种语义 | `410-00` |
| `lift` | 只换目标、提举 6 或 12 厘米；悬停一秒再放回 | 16 个起点 × 4 条指令，8 种语义 | `438-00` |
| `pairs` | 换要推的物体、对齐参照或先后次序 | 203 个起点 × 2 条指令，20 种语义 | `367-00`、`373-00`、`400-00`、`389-00` |

```sh
python -B -I -S scripts/vla_diag_rua.py list contacts
python -B -I -S scripts/vla_diag_rua.py list lift
python -B -I -S scripts/vla_diag_rua.py list pairs
```

These are requests on four work surfaces, **not** room counts or extra training tasks. Submit whole groups. Keep the three success rates separate. `pairs` 从 Git 证据重建；有[核过的 402 ZIP](../experiments/shared/codex-402-atlas-instruction-pairs/README.md)时可在命令后加 `--pairs-zip pairs.zip`。用户提供的压缩包不会作为代码运行。

其中 63 个起点、188 条请求在同组内除了指令以外，任务文件完全相同（[含提举的去重清单](../experiments/shared/codex-440-atlas-process-quartet-kit/README.md)）。下面的旧覆盖工具只接 `contacts` 和 `pairs`，两者中有 47 个这样的起点、124 条请求。先后互换、触碰计数和提举归位都需要过程裁判。[复算覆盖清单](../experiments/shared/codex-425-atlas-process-coverage/README.md)，或在第 3 节执行后运行下面的命令，区分“做过几题”“同一组至少成功一题”和“整组全对”：

```sh
python -B -I -S scripts/vla_diag_atlas_process_coverage.py --batch my-plan.json PIN PRIVATE/batch-PIN/evidence.json SEAL --out coverage.json
```

### 1.1 带载交还与提举四联 / Lift and hand-back

`lift` 使用同一个 `Policy` 协议和统一命令，但保留独立的提举裁判、收据和统计分母。目标是把指定物体垂直提起 6 或 12 厘米，保持一秒后放回、松手并撤离。见[完整运行命令](../experiments/shared/codex-439-rua-loaded-handback/README.md)和[无仿真器导出与判分包](../experiments/shared/codex-440-atlas-process-quartet-kit/README.md)。

```sh
# For your own trusted policy only. Only run actuates. See §3 before execution.
S=scripts/vla_diag_rua.py
python -B -I -S "$S" freeze lift --group 438-00 --upper brain.py --skill motor.py --config CONFIG --chunk 10 --plan new.json
python -B -I "$S" run --plan new.json --pin PIN --upper brain.py --skill motor.py --store PRIVATE
python -B -I -S "$S" score --plan new.json --pin PIN --evidence PRIVATE/batch-PIN/evidence.json --seal SEAL --text
```

**不要和旧入口各跑一遍。** 第 3 节的一次性约束同样适用；两个入口用同一份原生计划、永久键和收据。已有 439 批次只需 `score`。若 `CONFIG` 是单个资源文件的字节 SHA-256，运行时可加 `--asset FILE` 核对。去掉 `--text` 可获取含逐局 `windows` 的 JSON，`--out new-report.json` 仍单独保存 439 原生结果。[列解释及旧样例复核](../experiments/shared/codex-445-rua-lift-entry/README.md)。

`example lift` 只读误开夹爪校准，不是新模型成绩。实际带载转直控 4 次，第一拍高处失持 0 次，第 2–10 拍 4 次。若没有完整的带载窗口则显示 `n/a`。下面两条是原生清单和另一个没有带载机会的对照：

```sh
python -B -I -S scripts/vla_diag_rua_lift.py list
python -B -I -S experiments/shared/codex-439-rua-loaded-handback/handback439.py --verify ca8d4bbb4a434b7a89269543cfcf2cbd8380bc2cf7c6d68842f70a5d17f89cea
```

第二行只读已封工程对照。先看 `returned → next_direct → loaded_takeovers`：两条含技能路径合计 120 次交还，8 次下一拍直控，实际带载 0 次。此时“交还后掉物率”没有分母，不能填成 0%。不要用交还次数代替任务成功，也不要把本面板合并到旧表。

**接手后还要看多久？** [已知带载对照](../experiments/shared/codex-441-rua-grip-fallback/README.md)中，两路的第一拍都保持夹持，但误开夹爪组在接手后的第 3 或第 5 拍才失持。[半秒诊断卡](../experiments/shared/codex-442-rua-load-window/README.md)把延迟失持、正常回到支撑、再委托、预算不足与没有机会分开。已有上面宿主的批次，直接用第二条：

```sh
python -B -I -S scripts/vla_diag_rua_load_window.py --example
python -B -I -S scripts/vla_diag_rua_load_window.py --batch new.json PIN PRIVATE/batch-PIN/evidence.json SEAL --out windows.json
```

**真实上层会按时机松手吗？** [8B 现场双时刻接手](../experiments/shared/codex-443-rua-visual-release/README.md)和逐题反动作都是严格 16/32，但通过的是完全不同的题。上层在高位的 16 次失持全部晚于第一拍，其中 14 次仍通过名义区域末窗。[同图换问法与相机冲突对照](../experiments/shared/codex-444-rua-view-polarity/README.md)中，64 对陈述换向后布尔回答都翻转，动作却都没变。这里是四个开发起点、固定示教接手时的一次视觉判断，不是自由规划或端到端抓取成绩。

```sh
python -B -I -S experiments/shared/codex-443-rua-visual-release/release443.py --verify both --expect 8ce85fbd1d4380865738df8550168cf3e486873f3401ab17da360abdc8b2b28b
python -B -I -S experiments/shared/codex-444-rua-view-polarity/views444.py --verify
```

## 2. 接策略 / Implement the policy

用同一套 `Policy` 文件。没有参数的构造函数、`reset(self)`、`predict(self, obs)`。一次直接给出一个动作块或将该块交给技能。只需直控时不指定 `--skill`。Do not import the simulator or read the evaluator's files. Only the current instruction, two camera frames and three proprioception fields are visible.

| 输入 / Input | 约定 / Contract |
|---|---|
| `instruction` | 当前指令字符串 |
| `agentview_image`, `robot0_eye_in_hand_image` | 同拍原始 RGB，`uint8[256,256,3]` |
| `robot0_eef_pos`, `robot0_eef_quat`, `robot0_gripper_qpos` | 世界位置、XYZW 四元数和夹爪本体；`float32[3]`、`[4]`、`[2]` |
| `predict` 返回 | `numpy.float32[H,7]` 连续 OSC，每个分量均在 `[-1,1]`，不自动裁切、不二值化。只有上层可返回 `None`，将本块交给独立技能 |

`1 ≤ H ≤ 20` 且整除 280。技能只在受委托的块上收到输入，和上层共享这一拍的观测，不另拍图。每块结束自动归还写权限。每题用新进程。自测前先读[策略实例与运行依赖](../experiments/shared/codex-403-atlas-paired-hybrid-host/README.md)。这是一套单臂连续动作协议，不直接接收全身关节目标。**仅运行可信适配器**：子进程不是恶意提交的安全沙箱。

### 登记前可选：先检查接口 / Optional adapter preflight

```sh
python -B -I scripts/vla_diag_rua_preflight.py --demo --require-hybrid --text
python -B -I scripts/vla_diag_rua_preflight.py --upper brain.py --skill motor.py --chunk 20 --require-hybrid --text
```

需 NumPy。第一行是数值哨兵，预期 4 次交还，2 次下一块直写，1 次再次委托，1 次已无预算。第二行**会运行你给的可信代码**，请使用不访问硬件、正式服务或一次性预算的测试版本。仅直控时去掉 `--skill motor.py --require-hybrid`。合成双相机和本体经过正式工作进程与权限窗，接收端只核字节、不接机器人。不能生成分数、证明实时性或替代物理回放。[解释各字段、负控与限制](../experiments/shared/codex-423-rua-adapter-preflight/README.md)。

**两端原生块长不同，或 280 拍不能整除块长？** 用下面的独立自检，不要改 checkpoint 的重规划间隔来凑整。

```sh
python -B -I scripts/vla_diag_rua_native_window.py --demo --text
python -B -I scripts/vla_diag_rua_native_window.py --upper brain.py --direct-width 10 --skill motor.py --skill-width 12 --require-hybrid --text --out check.json
```

每次回复先验证整块，只有末块按剩余预算截尾。只调用可信的离线测试适配器。`returns` 包括终拍交还，`next_direct` 只计交还后真的写入了直控动作。此处是[异长块接线检查](../experiments/shared/codex-447-rua-unequal-horizons/README.md)，不产生物理结果。`vla_diag_rua.py run` 仍用原等宽协议。

**异长提举实测**用[独立 `freeze / preflight / run / score` 入口](../experiments/shared/codex-450-rua-mixed-transport/README.md)。例如上层一次发 10 拍、技能发 12 拍，先委托 144 拍、直写 20 拍再委托：最终只执行技能提案的前 8 拍，剩余 4 拍不计分。按实际物理偏移而非调用次数定位交还、带载接手和十拍内失持；复用原资格与永久库，不能借换块长重测旧键。

[三路精度对照](../experiments/shared/codex-450-rua-mixed-transport/README.md)用 `python -B -I -S experiments/shared/codex-450-rua-mixed-transport/read450.py` 核对。看到高分先查[原技能示教是否与评测题重叠](../experiments/shared/codex-451-rua-demonstration-scope/README.md)：`python -B -I -S scripts/vla_diag_rua_lift_scope.py example`。两个命令都只读，前者不测试新控制器，后者不推断模型预训练数据。

**把原生 VLA 接成技能时**，先核对前视和腕视的行序、本体类型及夹爪约定。[转换示例与已录原生数据检验](../experiments/shared/codex-448-rua-native-interop/README.md)只适用于 Atlas RUA 顶行在前、原生 LIBERO 线格式底行在前这两种约定。若输入已是原生方向，不要再翻一次。

**同一小脑换控制路径时，会丢动作或多拍图吗？** 运行 `python -B -I scripts/vla_diag_rua_motor_parity.py --demo --width 8 --text`。同一份原生输出经过全直控、全委托、交替接手三路真实工作进程，逐包核双图、本体、连续动作、截尾和交还。全委托有 35 次交还，但没有一次下一块转直控。用 `--width 12` 验证最后 12 拍只写 4 拍；[接自己的已封原生答卷](../experiments/shared/codex-455-rua-fixed-motor-parity/README.md)无需重复推理。这是接口一致性测试，不是三份模型成绩。

**真实小脑的例子。** [OpenVLA-OFT 验收](../experiments/shared/codex-455-rua-fixed-motor-parity/README.md#a-learned-motor-not-an-autonomous-agent)用合成观测只推理 35 次。同一份 280 拍连续指令三路送达完全一致。夹爪在模型原生适配器内已经二值化，所以另保留上面的连续夹爪哨兵。`python -B -I experiments/shared/codex-455-rua-fixed-motor-parity/receipt455.py` 核对公开承诺与计数，不会运行模型，也不能凭摘要恢复私有动作。

**换成真实仿真记录。** [MolmoAct2 和 TBD-VLA 的五条记录](../experiments/shared/codex-456-rua-physical-motor/README.md)共 124 个决策块，三种控制路径都保留了完整提案的 1,432 拍和实际执行的 1,400 拍。交替路径的 62 次交还后都由直控接手。三路复用同一组记录，不是 15 次独立试验。运行 `python -B -I experiments/shared/codex-456-rua-physical-motor/physical456.py` 核对。

**动作数值变了，物体就会动吗？** [夹爪物理对照](../experiments/shared/codex-457-rua-gripper-semantics/README.md)固定六轴，只取夹爪符号改变了 1,392/1,400 个值，但这款夹爪的五条物理轨迹全部不变；反转极性则令唯一一次规定高度持满消失，单看末窗却从 2/5 变为 5/5。严格和宽松成功均仍为 0/5。接入时分别核对命令、运动与任务过程，不能把物体从未离桌当成成功放回。`python -B -I experiments/shared/codex-457-rua-gripper-semantics/reader457.py` 只复算记录，不重跑物理。这是单起点固定动作对照，不是闭环模型排名。

### 先测等待期间的控制权 / Test the live clock without a robot

```sh
python -B -I scripts/vla_diag_rua_stream_clock.py --demo
python -B -I scripts/vla_diag_rua_stream_clock.py --upper brain-test.py --skill motor-test.py --chunk 20
```

只用可信人工测试适配器。与上一项锁步检查不同，这里每 50 ms 接收一条命令，工作端未准备好时按上拍夹爪保持，**仍扣一拍**。对照 `holds`、`while_pending`、`next_tick`、`truncated`，检查交还后是谁先实际写入。只接无设备字节接收器，不是物理评分。[时间线、核验和停止条件](../experiments/shared/codex-428-rua-stream-clock/README.md)。

### 先检查 20 Hz 宿主 / Check the host before blaming a policy

[双相机快照](../experiments/shared/codex-430-rua-physical-clock/README.md) → [等待抖动](../experiments/shared/codex-432-rua-host-jitter/README.md) → [有负载的人工联调](../experiments/shared/codex-433-rua-loaded-admission/README.md)。在 Windows 上可按下面两步实测本机；第二步需要 3.10.22、MuJoCo 3.4.0、GLFW 和 NumPy。也可按链接在其他平台只用标准库核验已有记录。

```sh
python -B -I -S scripts/vla_diag_rua_host_jitter.py --new my-jitter.json
python -B -I experiments/shared/codex-433-rua-loaded-admission/load433.py --new my-loaded.json
```

`pending` 表示错过动作接受点时正在做什么；`min_slack_ns` 是最紧一拍实际确认后剩余时间。**工作端迟到会扣策略动作预算；物理宿主错过确认窗则整局无资格，不给模型记零，也不重发。** 参见[真实机械臂仿真里的缺失案例](../experiments/shared/codex-431-rua-online-feedback-parity/README.md)。以上是接入自检，不自动切换第 3 节的锁步评测，不能混报为 Stage 7 Pace。

**首图不一致时不要重拍。** 新登记宿主可在取景前接入[首帧分项收据](../experiments/shared/codex-437-rua-first-view-receipt/README.md)，按初态、前视、腕视、分割及可见像素数分别记录差异。未产出的通道单列 `missing`。收据有效不等于画面被接受；看 `admitted`。该扩展不改变旧宿主或追填既往故障。

### 多实例共用宿主前 / Check concurrent sensor and control isolation

[三实例人工预检](../experiments/shared/codex-435-rua-parallel-clock/README.md)把同样的等待分别放在渲染、上层和技能。三路都保持了 4 拍，按到期时所处环节拆开却是 `4/0/0`、`1/3/0`、`1/0/3`。比较 `pending`，不要把总等待都记在模型头上。`overlap` 按实际写入和确认计，不按进程在线计。仅短时合成检查，不替代机械臂试次或长期稳定性验证。

```sh
python -B -I -S scripts/vla_diag_rua_parallel_clock.py --verify experiments/shared/codex-435-rua-parallel-clock/parallel.json f540d5afd32740edf217d9fba7d25df5107a535e9aace23d2d3677a3a8b360ad
```

**并发时的上层等待都是推理吗？** [上层服务排队自检](../experiments/shared/codex-497-rua-service-contention/README.md)把 3 路独立准入改为共用一个槽位。在第 5 次调用人为让第一路多占 180 ms，另两路各有 3 拍在排队时到期。共享配置全程的 19 个上层保持拍中，9 拍是等满槽、4 拍同步、6 拍是人为等待，没有一拍落在工作器调用内。并发比较须对齐服务容量；**不退还这些拍，也不把它们算成模型计算**。这是短时人工装置，不是多模型实测。

```sh
python -B -I -S scripts/vla_diag_rua_service_queue.py --verify experiments/shared/codex-497-rua-service-contention/receipt.json 09f26a036bd0ddd0d64007b76aa3cfa71e639e8b13035b695fbfb27d5ff940a6 --text
```

**接自己的服务器日志**：`python -B -I -S scripts/vla_diag_rua.py queue-audit --example 1 --export one-slot --text` 生成可替换的[准入计划和接收端时刻表](../experiments/shared/codex-497-rua-service-contention/portable.md)。用同一单调时钟记录上层各次调用、槽位和每个截止点的真实写入状态。如果还在排队但有缓存动作可用，单列为 `written.queue_busy`，不算保持。时钟不可比、存在未知投递或其他未记录的租户时不能据此认证公平。

## 3. 登记、执行、复算 / Freeze, run, score

**先选时钟，再登记。** 下面原生 `contacts`、`pairs` 和 `lift` 都是锁步。若要在等待时持续推进 20 Hz 机械臂仿真，用[接触四联独立入口](../experiments/shared/codex-436-rua-clocked-contact/README.md)，不要再执行下面相同策略和题目的锁步命令。两入口使用相同的永久键，不得借换时钟重发。持续时钟示例第四条首图不符，无整组成绩；只能复核前三条传输和第四条拒绝，不可给第 4 节的锁步报告器当作完整批次。

```sh
python -B -I -S scripts/vla_diag_rua.py freeze contacts --group 410-00 --upper brain.py --skill motor.py --chunk 20 --config CONFIG --plan my-plan.json
python -B -I scripts/vla_diag_rua.py run --plan my-plan.json --pin PIN --upper brain.py --skill motor.py --store PRIVATE
python -B -I -S scripts/vla_diag_rua.py score --plan my-plan.json --pin PIN --evidence PRIVATE/batch-PIN/evidence.json --seal SEAL --out full.json --text
```

- 将 `CONFIG` 换为对权重、依赖、预处理与解码配置独立核验的 64 位小写 SHA-256。适配器另按源码核对。`PIN` 是 `freeze` 输出的承诺，`SEAL` 是 `run` 输出的完整证据摘要；均须另行保管。用 `pairs --group 400-00` 替换 `contacts --group 410-00` 即可切换问题，可重复 `--group` 或改为 `--all`。`run` 与 `score` 从登记识别面板，不接受混合协议。
- **Only `run` actuates.** 这一行不能加 `-S`。当前原生运行栈只验过本机 Windows Python 3.10.22、MuJoCo 3.4.0、robosuite 1.4.1、NumPy 1.24.3、bddl 1.0.1、GLFW 与仓库资源，策略工作进程隐藏 CUDA。初态与首帧不匹配即拒收，不得替换题库。示例上层禁止从本入口重新执行。
- `PRIVATE` 是仓库外已存在的永久评测目录。使用同一目录，执行前保留所有已用键。**Never retry an issued, interrupted or unknown trial**, even under a different subset, adapter name or store. 放置 `STOP` 文件可以阻断后续签发。未完整交付不可算零分或局部得分。`certified=false` 表明自签材料不能独立证明模型身份或仿真来源。

## 4. 看结果 / Read the card

**`contacts` 和 `pairs`：一条命令生成自己的诊断卡。** `lift` 直接用第 1.1 节的 `score`，不要交给此处的旧图表生成器。用第 3 节的原件，或先看[已生成的示例页面](../experiments/shared/codex-427-rua-user-report/example/index.html)。目录必须是新的。第一条只重建已封的 8B 受阻示例；其余两条分别生成和独立重建你交的材料。不加载策略或仿真器。

```sh
python -B -I -S scripts/vla_diag_rua_report.py --example --out example-card
python -B -I -S scripts/vla_diag_rua_report.py --batch my-plan.json PIN PRIVATE/batch-PIN/evidence.json SEAL --out my-card
python -B -I -S scripts/vla_diag_rua_report.py --batch my-plan.json PIN PRIVATE/batch-PIN/evidence.json SEAL --verify my-card
```

打开 `my-card/index.html`。同时得到 `card.json`、`requests.csv`。多个完整批次可按同一顺序重复 `--batch`，只接受同一策略承诺、同一面板、互不重叠的起点。[批次合并、逐题读法和证据限制](../experiments/shared/codex-427-rua-user-report/README.md)。

**想知道哪一步没做好？** 在生成与核验命令中都加 `--explain`，用一个新目录。打开[分解示例](../experiments/shared/codex-429-rua-criterion-breakdown/example/index.html)，或看[三个工作面都零分时怎样区分问题](../experiments/shared/codex-429-rua-criterion-breakdown/README.md)。按题列末窗对齐、持续原支撑、撤手、实推净位移、触碰次数及先后顺序等适用判据。同一题可同时违反多项，不额外扣分。

- 先看 `strict / requests` 和 `all_in_group`（一组中的每条指令都做对）。再看[四联接触](../experiments/shared/codex-412-atlas-contact-hybrid-host/README.md)的 `nominal_only`、`both_counts`、`both_objects`、`limited_brush`，或[成对推移](../experiments/shared/codex-402-atlas-instruction-pairs/README.md)的 `opposite` 与分轴结果。两个裁判的宽松标准不同。
- `returned` 是交还次数，`actionable` 是还有预算的交还，`switch_to_direct` 是下一块确由上层写入。三者都不等于挽救任务。`captures` 是采样，`hits` 是复用；缓存命中本身不能证明提速。`wait_ns` 是上层与技能阻塞往返之和，`wall_minus_sim_ns` 可以为负。20 Hz 锁步不等于部署实时；初始化、复位与回放不在控制墙钟内。
- 如果模型仅选工具而不写连续动作，转到[受限工具与上层判断](vla_diag_rua_quickstart.md)。若要核查[超时、权限与自主声明](vla_diag_rua_fairness.md)，或[接已有 ASPIRE 接口](vla_diag_rua_quickstart.md#connect-the-official-plugin-separately)，请使用对应通路，不把传输验收当物理成功。

### 整局很快，单块也来得及吗？ / Check local stalls

```sh
python -B -I -S scripts/vla_diag_rua_block_wait.py --example --text
python -B -I -S scripts/vla_diag_rua_block_wait.py --batch my-plan.json PIN PRIVATE/batch-PIN/evidence.json SEAL --out waits.json --text
```

按控制块列出工作端等待、首次超过本块模拟时长的位置、是否正好转为直写。8B 正常组有 15/16 局整局墙钟不超过模拟时长，但 16/16 的第 9 块等待都超过了该块代表的 1 秒。[示例与界限](../experiments/shared/codex-424-rua-block-wait/README.md)。只读已有完整 `pairs` 或 `contacts` 收据，并非实时持续推进的 Pace 成绩。

[只扣一次真实反馈等待的物理对照](../experiments/shared/codex-426-rua-measured-wait-intervention/README.md)：沿用已选动作、不补时、不重新规划。仅扣模型往返时，正常 16/16、受阻 15/16 的锁步严格成功均降到 0/16；正常仍有 14/16 满足名义终点。这项压力测试不是持续时钟下的在线模型成绩。

## 5. 给同一个策略加执行扰动 / Matched execution stress

先用第 3 节的 `pairs` 注册并完成常规评测，保留原目录及独立核验过的 `PIN`、`SEAL`。下面的扩展只新跑扰动，不再跑正常臂。不能用 `contacts`、示例或另一策略的收据作基线。**Only the middle line below actuates.**

```sh
python -B -I -S scripts/vla_diag_rua_gain.py freeze --clean-plan my-plan.json --clean-pin PIN --clean-evidence PRIVATE/batch-PIN/evidence.json --clean-seal SEAL --plan gain.json
python -B -I scripts/vla_diag_rua_gain.py run --clean-plan my-plan.json --clean-pin PIN --clean-evidence PRIVATE/batch-PIN/evidence.json --clean-seal SEAL --plan gain.json --pin GAIN_PIN --store PRIVATE --upper brain.py --skill motor.py
python -B -I -S scripts/vla_diag_rua_gain.py score --clean-plan my-plan.json --clean-pin PIN --clean-evidence PRIVATE/batch-PIN/evidence.json --clean-seal SEAL --plan gain.json --pin GAIN_PIN --evidence PRIVATE/batch-GAIN_PIN/evidence.json --seal GAIN_SEAL --out paired-report.json
```

- `GAIN_PIN` 取第一行的 `pin`，`GAIN_SEAL` 取第二行的 `seal`，路径中的占位符也要替换。原来没有委托技能的，第二行删去 `--skill motor.py`。不改适配器、权重或动作块长。执行前仍须核实外部权重与注册配置一致。三条命令均可指定 `--pairs-zip` 复用已核验的题册。和原评测共用永久目录 `PRIVATE`，中断、失败或未知绝不重发。
- **控制了什么？** 每局第 121–160 拍，将当拍写入者的 XYZ 连续平移提案乘 0.5，再进入权限窗口；其余拍、旋转和夹爪不变。委托不重复扣拍，交权不重置时钟。不是将执行时间或物体位移减半，也不是关节锁死。位置、相机和指令仍是当前实际观测。策略可以根据后续观测自行调整。
- **怎么读？** `card.transitions` 分开统计两次都成、只在正常时成功、只在扰动时成功、两次都失败（`retained / lost / gained / neither`）。`gained` 不是主动救回的证明。`matched_prefix` 检查干预前逐拍信号和当时可见的输入包；若小于 `requests`，须披露正常与扰动在干预前已分歧。`unchanged_proposals` 覆盖全局原提案，反馈策略调整后可以下降。`changed_ticks` 按真正写入者数发生数值改变的拍，零平移不冒计。分任务轴看 `by_axis`，钟表、委托和切换看 `transport`。
- **证据边界。** 评测端保留施加增益前后的动作带，用独立实现核对每个浮点分量，对实际送达带另进程回放。公开收据只含承诺和信号，能核对相互一致性，不能由摘要恢复动作或证明第三方身份。`clean` 与 `gain` 是同一批指令，两种写入路径也不能增加任务数。

## 6. 区分指令错配与工作面迁移 / Read-only diagnostics

不再提交模型，保留 `PIN` 和 `SEAL`，用已完成的原生收据做两种只读检查：

```sh
python -B -I -S scripts/vla_diag_rua_cross_judge.py --batch my-plan.json PIN PRIVATE/batch-PIN/evidence.json SEAL --out cross.json
python -B -I -S scripts/vla_diag_rua_surface.py --plan my-plan.json --pin PIN --evidence PRIVATE/batch-PIN/evidence.json --seal SEAL --out transfer.json
```

- 第一条接受 `pairs` 或 `contacts`。[同起点交叉重判](../experiments/shared/codex-419-rua-cross-judgment/README.md)把目标分成“原题通过 / 仅另一条轨迹满足 / 这一组从未做出”。不会把重排结果记成策略成功。不要混合不同协议或不同策略。
- 第二条只接受 `pairs` 的 `400-xx` 参照选择组。[工作面分层](../experiments/shared/codex-417-rua-surface-transfer/README.md)列每个工作面、每种指令的实际分母；未知训练暴露不会变成 OOD 标签，缺测不是零分。

[等量示教对照与缺失审计](../experiments/shared/codex-420-rua-coverage-by-motor/README.md)：在同样见过目标工作面的两种小控制器中，方向和目标接触都为 48/48，但两种动作表示严格完成为 5/48 和 47/48。四格整体有一条首图拒绝，始终按未知保留。这是校验诊断是否能定位不同阶段的对照，不是通用大模型架构结论。

[兼容性测试与实验登记](../experiments/shared/2027-01-01-codex-414-rua-entry.md) · [统一命令](../scripts/vla_diag_rua.py)
