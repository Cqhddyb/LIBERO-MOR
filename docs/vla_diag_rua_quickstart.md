# RUA evaluation: Atlas and the RoboRSIBench/ASPIRE interface

**换个目标，代理会换侧吗？** [双候选角色审计](../experiments/shared/codex-502-rua-role-pair-kit/README.md)用 `role-pair-audit` 接收自己的账本，区分点名保护、只在图中出现、资料不全和当过目标。`python -B -I -S scripts/vla_diag_rua.py example role-transfer --text` 复核[一次未完成的在环实验](../experiments/shared/codex-501-rua-bystander-transfer/README.md)，分列选槽、独立回放与未知结局。

**第一次接入连续动作策略？** [从一条命令开始 / Direct & Hybrid quickstart](vla_diag_rua_start.md)：`python -B -I -S scripts/vla_diag_rua.py example --text`。同一个适配器可跑成对推移和四联接触。只做工具选择、不能直接写连续动作的代理请继续读本页。

**[上层回答真的改变本局后续了吗？](../experiments/shared/codex-413-rua-live-takeover/README.md)** `python -B -I -S scripts/vla_diag_rua.py example live --text` 从公开记录复算。8B 收到本局观测后，32 次进度判断都对，受阻 16 局仍有一局物理失败。模型往返已计入本局上层等待，仿真是锁步，不是实时部署。以下离线菜单对照不能替代在环结果。

**[什么时候应当收回控制权？](../experiments/shared/codex-409-rua-takeover-kit/README.md)** [看 8B 接管卡](../experiments/shared/codex-409-rua-takeover-kit/report.html)或在无 GPU 的机器复算。对同一批可挽回的失败，附本体时换个工具编码，救回从 15/15 变成 2/15。同时看正常改坏、实际机会以及跨编码的一致性。[再交换选项行序](../experiments/shared/codex-411-rua-code-position-factorial/README.md)，四种菜单下都能在正常时继续、受阻时接管的仅 1/16 条指令。离线选工具后查两条已实跑的后续，不是实时闭环；新策略须由可信评测端另供原始观测。

**上层会纠错，还是不管发生什么都改道？** 先看[同图换指令](../experiments/shared/codex-385-rua-schema-constrained/report/report.html)，再看[改道收益与代价](../experiments/shared/codex-386-rua-route-consequences/report/report.html)。2B 语法受限选择器在普通视觉组只答对 1/32 对移动双问。仅对手与请求相符的 48 格查两条实跑路线：救回 12/12，同时改坏 25/27。**这不是 2B 在线机器人成功率。** 用 `python -B -I -S scripts/vla_diag_rua_route_consequences.py --example --out my-route-card` 生成报告，或[接入自己的独立账本](../experiments/shared/codex-386-rua-route-consequences/README.md)。

**[打开一页 RUA 过程卡](../experiments/shared/codex-366-rua-process-report/transfer-8b/report.html)** · [用自己的四桌面上层账本生成同款报告](../experiments/shared/codex-366-rua-process-report/README.md) · [逐位置追查](../experiments/shared/codex-366-rua-process-report/transfer-8b/positions.csv)。`python -B -I -S scripts/vla_diag_rua_process_report.py --example transfer-8b --out my-report` 从原件生成 HTML、JSON 和 CSV。固定技能上层的结果只在本协议内比较；拥有连续动作写入权限的 Direct / Hybrid 走 [Open Control](vla_diag_rua_open_control.md)。

**Open-RUA Hybrid / 先查接口再看成绩**：在仓库根目录用 Python 3.12（NumPy、Pillow）运行 `python -B -I scripts/vla_diag_rua_fairness_audit.py`，复核[读取权限、超时、交还及模型误报](../experiments/shared/codex-360-rua-fairness-audit/README.md)。[官方 ASPIRE Worker 实际 IPC](../experiments/shared/codex-359-rua-aspire-wire/README.md)使用固定回复和双端点动作，仅检验传输，不证明单臂控制或物理成功。新接入的 [044 Exam 收据与独立裁判如何生成诊断卡](../experiments/shared/codex-355-rua-full-process-bridge/README.md)另列，不能直接把 IPC 记录当作物理结果。

**[物理完成与自主声明 / Check versus DONE](../experiments/shared/codex-343-rua-claim-gate/README.md)**：在 32 个相同条件上，2B 比 8B 少做成 3 次，却多拿到 8 次自主确认，因为它每次都报完成。分列实测完成、确认、误报和漏报。可用单文件标准库工具核对新结果。

**[单主臂实测 / One arm, two fingers](../experiments/shared/codex-363-rua-single-arm-settling/README.md)**：正式 ASPIRE Worker + 固定程序 + MuJoCo 伺服台。一个预定控制拍实际占用了 11 拍；另一例工具返回 OK 时指端仍差 32.55 mm。单列计划拍、实际拍、工具返回、夹爪到位和任务裁判，不把它们相互替代。这不是 LIBERO 抓放成绩。[用单文件脚本审计自己的执行日志](../experiments/shared/codex-364-rua-motion-audit/README.md)。

## Start here / 从一份报告开始

**交还后，下一块是谁写的？** [看实测对照卡](../experiments/shared/codex-405-rua-paired-path-card/example/report.html) · [用自己的直控和分块委托记录生成报告](../experiments/shared/codex-405-rua-paired-path-card/README.md)。160 次交还里，144 次下一块仍是委托，16 次才转为上层直控，其中 12 次在接触中完成切换。这是同一学习策略的路径校准，不是两个模型的排行榜。

**先测指令执行还是固定动作？** [下载后可独立使用的三类任务对照包](../experiments/shared/codex-402-atlas-instruction-pairs/README.md)可导出同一起点的两条任务，并将两次真实轨迹逐一按原要求和反向要求重判。三类共 203 对、406 条请求，跨类去重 20 种语义。 想直接测自己的策略？[只写 `Policy.predict` 与 `reset`，让宿主完成复位、缓存、委托、逐拍测量和回放](../experiments/shared/codex-403-atlas-paired-hybrid-host/README.md)。

**换菜单后答对更多，等于听懂了吗？** [比较两个真实上层的同图同题结果](../experiments/shared/codex-397-rua-menu-8b/README.md)。8B 两版均答对的 18 题全是远处先动，2B 的 2 题全是近处先动。同图两种相反指令、两版菜单四格全对：两者均为 0/32。建议同时保留换指令与换菜单两个对照。

**单题正确率接近，动作选择稳定吗？** [双菜单评分包与示例卡](../experiments/shared/codex-396-rua-menu-kit/README.md)把两条工具说明对调，模型从 33/64 到 32/64，但 61 次选择随首项翻转。下载权重之前即可复核，自己的无历史代理只需接两个回调。它只测选择，不给机器人成功分。

**有控制权，能识别什么时候该接管吗？** [同一套 16 个输入的 2B 与 8B 诊断卡及外部接入](../experiments/shared/codex-401-rua-paired-recovery-card/README.md)。在给定顺序的 8 对正常/失速实测中，两模型都没救回 6 个可挽回的失败，但误触发和实际动作改变不同。`python -B -I -S scripts/vla_diag_rua_paired_recovery.py --example 8b --out my-recovery`

**模型何时真的救回任务？** [交还后在线视觉干预](../experiments/shared/codex-394-rua-visual-return/README.md)在同一条件下比较故障与假干预。即使给定正确顺序，已有反馈路径能挽回的 6 次失败，真实上层一次也没救回。两起点、24 次去重物理执行，不是通用代理排名。

**交还成功，动作就执行了吗？** [查看双物顺序与交还后运动损失](../experiments/shared/codex-392-rua-delivery-card/README.md)。同样 1/4 严格成功，一组过早开始第二件，另一组没完成第二件。`python -B -I -S scripts/vla_diag_rua_delivery_card.py --example --out my-return-report` 复核每次权限交还、实际动作和物体轨迹。固定控制器实验，不是代理排名。

**途中反馈与改道 / Feedback under disturbance**：[三张报告的离线包](../experiments/shared/codex-387-rua-feedback-kit/README.md)分开复核在线控制、同图换指令、救回与误改。解压后运行 `python -B -I -S verify.py`。若要问“委托次数相同，换到别的请求上有没有用”，再用仓库里的[干预次数与整组覆盖工具](../experiments/shared/codex-388-rua-intervention-count/README.md)。在已测 Hybrid 分支上，同样委托 11 次、成功 19 次，双向都过的复位可以是 3–9 个；真实控制器为 5 个。

**[Offline ZIP / 无需完整仓库的复核包](../experiments/shared/codex-331-rua-tabletop-kit/README.md)**: verify the published ZIP digest, extract into an empty folder and run `python -B -I -S verify.py`. This rechecks both CPU pilots, the paired SVG and the benchmark controls. Use `participant --help` for a sealed 322 pilot of your own.

**Four-table RUA / 四桌面统一复核**: [check the benchmark or audit your own 16-position pilot](../experiments/shared/codex-328-rua-tabletop-audit/README.md). The following standard-library command checks the camera, physical choices, action transport, text-only shortcut, retry allocation and early stops. It does not score a model.

```sh
python -B -I -S scripts/vla_diag_rua_tabletop_audit.py controls --verify experiments/shared/codex-328-rua-tabletop-audit/controls.json
```

**[Compare two real supervisors / 两个真实上层的配对诊断卡](../experiments/shared/codex-330-rua-tabletop-paired-peers/README.md)**: 2B → 8B strict finishes rose from 4 to 9 of 16. Both passed only 1/6 required same-instruction switches, on different pairs. The 8B supervisor reported the wooden tray on every location call. Four resets, one object pair, not a transfer score.

**真实上层迁移评测 / Four-table transfer**: run `python -B -I -S scripts/vla_diag_rua_retry_trace.py` to verify all three reports below. Add `--position 5 7 449` to inspect a recovery, a retained success and an abstention. These are three views of the **same** Qwen3-VL-8B-Instruct run, not separate trials.

| Question | Evidence |
|---|---|
| 最终完成了吗？ | [332: 422/640 strict](../experiments/shared/codex-332-rua-tabletop-transfer/README.md#full-qwen3-vl-8b-instruct-result--4040-blocks), 39/57 necessary same-instruction switches passed on both sides. 160 resets, 44 ordered object pairs, only ten contribute to those switches. |
| 重试分给谁有影响吗？ | [361: exchange first choices](../experiments/shared/codex-361-rua-return-exchange/README.md). With B supplied as requested, exchanging choices within pairs changes strict finishes from 422 to 331. Offline lookup, not another policy run. |
| 重试真的救回任务了吗？ | [365: retry versus waiting](../experiments/shared/codex-365-rua-retry-witness/README.md). With B fixed to the **executed** destination, 116 retries rescued wrong placements, 120 retained existing successes, nine lost successes and 65 failed either way. |

[Verify a real 2B supervisor](../experiments/shared/codex-329-rua-tabletop-small-peer/README.md). It finished 4/16 positions. In all four, both first answers were wrong but comparing them gave the right action. The receipt reader distinguishes that pattern from two correct answers.

**Check a new host first / 接入前先验控制权交还**: [test a refusal at either decision point](../experiments/shared/codex-326-rua-return-smoke/README.md). Run `python -B -I -S scripts/vla_diag_rua_return_smoke.py exercise` for a synthetic dialogue or verify the 16 recorded physical stops offline. This does not qualify a model.

[View the one-page worked example / 查看真实评测报告](../experiments/shared/codex-314-rua-live-report/README.md). One command rechecks a complete 584-position transfer run with the recorded supervisor, no model download, simulator or GPU:

```sh
python -B -I -S scripts/vla_diag_rua_live_report.py --example --verify experiments/shared/codex-314-rua-live-report/example
```

| Goal | Entry point |
|---|---|
| Check the host without scoring a model | [Two self-tests](../experiments/shared/codex-312-rua-live-card/README.md): `python -B -I -S scripts/vla_diag_rua_live_card.py --example --text` |
| Run a new upper controller | [Live host](../experiments/shared/codex-305-rua-live-camera/README.md) and [named-skill adapter](../experiments/shared/codex-309-rua-named-skills/README.md#try-an-external-supervisor). Record the trusted plan digest before the run. |
| Get the report for one complete run | `python -B -I -S scripts/vla_diag_rua_live_report.py --ledger "$OUT/ledger.json" --plan "$PLAN" --out my-report` writes a page and JSON to a **new** directory. |
| Check a proposed set of return states | [Four-table window audit](../experiments/shared/codex-317-rua-tabletop-handback/README.md): check the actual delivery, not the planned action or later finish. No agent score. |
| Locate the earliest loss | [Physical options and information limits](../experiments/shared/codex-323-rua-decision-limits/README.md): distinguish an unavailable path, a first action that rules out success and a missed second route. |
| Measure the text shortcut | [Rebuild a previously locked instruction-only rule](../experiments/shared/codex-324-rua-text-baseline/README.md): `python -B -I -S experiments/shared/codex-324-rua-text-baseline/score324.py verify`. No live model. |
| Check if feedback was necessary | [Required-switch test](../experiments/shared/codex-313-rua-required-switch/README.md): first choices, second routes and physical finishes use the same precomputed opportunity sets. |
| Check early stops before connecting a model | [Split-decision self-test](../experiments/shared/codex-326-rua-return-smoke/README.md): `python -B -I -S scripts/vla_diag_rua_return_smoke.py exercise` sends 40 requests to a separate fixture process. No simulator or weights. |
| Try the four-table pilot | [Freeze a participant and check the score offline](../experiments/shared/codex-322-rua-tabletop-participant/README.md). 16 matched positions; distinguishes actual location, user intent, decision and physical execution. |
| Run a two-question supervisor | [Serial split-question adapter](../experiments/shared/codex-316-rua-composed-live/README.md): check the current and requested bins separately. The supervisor, not the host, must choose the second destination. |
| Diagnose the first decision offline | [Compare action, mismatch and two-bin questions](../experiments/shared/codex-315-rua-composed-router/README.md). The evaluator fixes the second route; not a live score. |
| Compare two completed runs | [Matched outcomes](../experiments/shared/codex-311-rua-live-interface-pairs/README.md): 279 vs 277 strict successes hid 232 flips on 584 matched positions. |

A host self-test is not a model result. The controlled two-return task is not a free-form tool-agent ranking. [Check fairness and timing](vla_diag_rua_fairness.md) before comparing participants.

## Live decisions and physical controls

**Prefer named skills to booleans?** [Run or audit a `wait`/`retry`, then `tray`/`basket` supervisor](../experiments/shared/codex-309-rua-named-skills/README.md). Try `python -B -I -S experiments/shared/codex-309-rua-named-skills/adapter309.py demo`. The supervisor only receives the current images and instruction. The host retains the same fixed skills and 280-tick grants. [Transfer result](../experiments/shared/codex-309-rua-named-skills/README.md#transfer-every-delivery-was-retried): 584/584 retries, 277 strict finishes, 113 witnessed finishes. Count needless interventions alongside rescues.

**Check an actual two-return run.** [Live 8B result and independent recount](../experiments/shared/codex-300-rua-live-split/README.md): 583/584 second destinations correct but 0/113 recoverable errors repaired. One tied reply stopped the episode; all 584 positions remain in the denominator. [Use the same interface with your worker](../experiments/shared/codex-301-rua-live-entry/README.md).

**For a new matched cohort, you can [keep one renderer per reset](../experiments/shared/codex-305-rua-live-camera/README.md).** Use `scripts/vla_diag_rua_fresh.py` for `freeze`, `run` and `score`. The worker is unchanged. Every hand-back still requires two real pairs and an independent replay. The [four-way control](../experiments/shared/codex-303-rua-camera-cost/README.md) measures software replay cost, not agent speed. Do not change the host for just one participant.

**Run a new supervisor live, without the original authors’ action tapes.** Start with `python -B -I -S scripts/vla_diag_rua_online.py demo`. The [two-return entry point](../experiments/shared/codex-301-rua-live-entry/README.md) rebuilds the initial skill from standard assets, asks whether to retry at tick 280, then sends fresh images at tick 560 and asks for the second destination. Use `freeze`, `run` and `score` in that order. Hardware-free `demo` is only a dialogue test; the full self-test runs physics but produces no agent score.

**中文接入**：先用上面的 `demo` 检查 JSONL 通信，再按[说明](../experiments/shared/codex-301-rua-live-entry/README.md)用 `selftest` 重新生成两条受控首段。正式接入只需实现外部工作端，读指令与当拍的前、腕两张 RGB，返回对应问题的布尔值或显式拒派。先单独冻结并跑开发 16 个位置，技术验收后再冻结跨组合 584 个位置。两次决策和三次委托各自验收，失败不重发。这个轨道评上层纠错和任务分派，不代替端到端 VLA。

**Did the supervisor distinguish two unfamiliar names?** [Target-exclusion control and external log grader](../experiments/shared/codex-297-rua-target-exclusion/README.md). Run `python -B -I -S experiments/shared/codex-297-rua-target-exclusion/score297.py verify`. Two requests on one cached view test the effect of changing the instruction. Keep camera refusals separate from invalid decisions.

**Grade recovery decisions on identical hand-backs.** Run `python -B -I -S experiments/shared/codex-296-rua-explicit-recovery/audit296.py verify` to [compare two visual workers across four tool orders](../experiments/shared/codex-296-rua-explicit-recovery/README.md#all-four-menus-no-best-order-selection). Use `grade` to score your own sealed responses. [Build the independent reader](../experiments/shared/codex-296-rua-explicit-recovery/release296.py) with `python -B -I -S experiments/shared/codex-296-rua-explicit-recovery/release296.py decision.zip`. See [offline instructions / 中文](../experiments/shared/codex-296-rua-explicit-recovery/reader.md) inside the resulting archive. These are decisions joined to existing physical branches, not new live rollouts.

**Let a supervisor explicitly request a retry.** The [simulator callback and working example / 仿真接入](../experiments/shared/codex-296-rua-explicit-recovery/portable.md) take one actual decision at hand-back, verify the two delegated blocks tick by tick and check independent physical evidence. Run `python -B -I -S experiments/shared/codex-296-rua-explicit-recovery/example296.py` to test the JSONL path without a simulator. This demonstration is synthetic; it does not count as an agent score.

**Try a hand-back decision without a GPU or private images.** [Feedback worker guide / 自有轨迹接入](../experiments/shared/codex-290-rua-feedback-guard/portable.md). Run `python -B -I -S experiments/shared/codex-290-rua-feedback-guard/tools290.py smoke` from the repository root to test a real JSONL process on synthetic frames. Replace `smoke` with `verify` for [the two archived supervisors](../experiments/shared/codex-290-rua-feedback-guard/README.md). Check wrong placements that went through **and** successful continuations the guard would have interrupted.

**Could the host have fixed what the supervisor reported?** [Check the same hand-backs, not two totals](../experiments/shared/codex-295-rua-report-to-repair/README.md). Run `python -B -I -S host.py verify` in the [combined kit](../experiments/shared/codex-295-rua-report-to-repair/portable.md). Report the fraction of recoverable mistakes flagged, the cost of needless intervention and the number of missing decisions. This is a fixed host response, not a retry chosen online.

**Do both skills hold on the same instruction?** [Joint decision audit](../experiments/shared/codex-291-rua-delegation-chain/README.md): run `chain.py` from its combined package. Compare the selected branch with the two forced first-placement outcomes. Do not multiply marginal percentages or interpret their intersection as autonomous success.

**Compare two visual supervisors, then score your own.** [Paired supervisor kit / 双物委托总入口](../experiments/shared/codex-284-rua-paired-routers/README.md): after extraction, run `python -B -I -S verify.py` for the two checkpoints on identical inputs and the same measured tools. Read the split-on-both-layouts column alongside the overall count. See the [operator guide](../experiments/shared/codex-284-rua-paired-routers/portable.md) for the 2B camera ablation, cache fault check and external grading protocol.

**One entry for a stateless supervisor:** [RUA-Flow · 接入与离线复算](../experiments/shared/codex-277-rua-flow-kit/README.md). Extract the kit and run `python -B -I -S flow277.py verify` to check the archived examples without installing a simulator or model. Use a validated private Tree-40 image archive for new workers. Report self-routed, clarification and hand-back scores separately. This is not an online speed test.

**Did the chosen tool actually satisfy the user's goal?** [Re-evaluate the recorded physical branches](../experiments/shared/codex-285-rua-physical-tools/README.md) with `python -B -I -S physical.py verify` inside the portable package. Use `physical.py grade` for an existing sealed 283 answer file. This separates tool mistakes from execution failures without re-querying the supervisor or treating an alternative trajectory as a retry.

**Does a router use the picture or follow word order?** [Check two physical layouts for the same instruction](../experiments/shared/codex-283-rua-visual-tool-binding/README.md). Use `python -B -I -S router.py verify` inside the standalone kit. Report split assignments correct on **both** layouts separately from same-bin selections, alias reversal and blank-camera controls. This tests skill selection, not manipulation success.

**Is a changed opinion evidence of better vision?** [Separate the two camera inputs](../experiments/shared/codex-287-rua-view-control/README.md) on the same split and same-bin requests. Measure tool changes among valid pairs separately from accuracy on all requests, and report the identities of paired gains and losses. The retained view can change the score without restoring spatial consistency.

**Did a recovery actually regrasp the target?** Run `python -B -I -S experiments/shared/codex-294-rua-receiver-motion/receiver.py verify --transfer` for [eight development and 292 transfer pairs](../experiments/shared/codex-294-rua-receiver-motion/README.md), or [use `measure` on your own two-body log](../experiments/shared/codex-294-rua-receiver-motion/portable.md). A moving container can satisfy a placement predicate without a confirmed target grasp.

**New Hybrid host?** Start with the [six checks before comparing agents](vla_diag_rua_fairness.md#what-to-check-before-attributing-a-gain-to-an-agent). Match a fixed direct command stream and a delegated one first, then test a live agent separately. `python -B scripts/vla_diag_rua_audit.py --fairness` rechecks published controls, **not your integration**. Use the linked host adapters to measure your own system.

**Can your supervisor ask before moving?** [Give it a destination update after pickup](../experiments/shared/codex-275-rua-clarify-destination/README.md). Run your own JSONL worker, then score the same decisions offline. Separate selective clarification, destination choice, recovery on blocked release, and the truth of `DONE`. For a comparison starting **before** pickup, [score Tree-40 answer files together](../experiments/shared/codex-274-rua-tree-moe/README.md) and report the alternate final actions separately.

**Handling a missing reply?** [Test your host offline](../experiments/shared/codex-265-rua-inflight-confirmation/README.md#verify-or-test-your-adapter). Distinguish a lost reply to an already completed block from a failure inside a simulator step. Only a confirmed completion allows a fresh suffix.

**Bringing a Direct or Hybrid evaluator?** [Run the single-placement judge preflight](../experiments/shared/codex-263-rua-judge-conformance/README.md#test-a-host-before-collecting-scores) without a GPU. Replace one callback to check strict, tolerant and supported outcomes against real and synthetic inputs before starting the policy.

**Judging two placements?** [Test a replaceable host callback](../experiments/shared/codex-273-rua-two-target-judge/README.md#test-your-own-evaluator) using `python -B -I -S check_host.py` inside the extracted package. Check the examples, then swap in your own judge. Compare strict, low-impact and synchronized verdicts on each ticket. A correct total alone can hide both false accepts and missed completions.

**Measuring joint robustness?** [Score the four conditions of one initial request](../experiments/shared/codex-266-rua-update-release-coverage/README.md#recount-or-evaluate-your-own-verified-host) with just two Python files. Keep the original goal or change it, each with a normal or interrupted release. Report individual outcomes, full families, both objects at a start and truthful completion separately. The [offline kit / 中文接入](../experiments/shared/codex-266-rua-update-release-coverage/README.md#portable-host-kit--中文接入) also generates a bound roster and empty host templates.

**Start with an evidence type, not a single RUA score.** A policy can choose a good
recovery from a supplied state, fail to reach that state on its own, or finish
the physical task without recognising success. The three require different checks.
Keep tool agents separate from the native VLA leaderboard.

**Did the robot execute the whole delegated block?** [Count planned, issued and acknowledged actions](../experiments/shared/codex-261-rua-grant-delivery/README.md#bring-your-own-host--在自己的宿主上使用). The fixed-block checker separates never-issued grants from time lost inside a grant and reports recovery ticks separately from the supplied prefix.

**Checking a fixed-duration delegation?** [Audit exact return obligations](../experiments/shared/codex-259-rua-handback-obligations/README.md#check-your-own-exact-tick-adapter) with the standalone `freeze` and `grade` commands. A final-tick hand-back is valid but leaves no movement budget. A matching number of callbacks does not rule out a lost or cross-robot return.

**Comparing two live services?** [Build the scheduled-outcome kit](../experiments/shared/codex-256-rua-scheduled-outcomes/README.md#offline-kit). With Python 3.10+ only, run `python -B -I -S check_scheduled.py verify` from the extracted directory. For your own paired study, freeze the trial order with `plan` before launching, validate the actual movements independently, then use `ledger` and `grade`. The card separates truncated motion, a late reply and a wrong declaration.

**Testing a skill selector?** [Build the RUA-Dispatch-253 offline kit](../experiments/shared/codex-253-rua-balanced-skill-dispatch/README.md#standalone-kit). After extraction, `python -B -I -S check_dispatch.py verify` shows where a better dispatch can actually help. Use `questions`, `freeze` and `grade` for your own worker. Only the exported text goes to the worker. This is not an online robot run.

**Checking a new evaluation host?** [Build the offline host kit](../experiments/shared/codex-249-rua-interleaved-hosts/README.md#offline-host-kit) and run `python -B -I check_host.py --synthetic` after extracting it. It checks role images, concurrent episode ownership under interleaved calls and continuous command transport. Add `--measurements my-writers.json` for a disconnected gripper codec. Built-in checks do not certify an external adapter.

**Does the action interface preserve commands?** [Build the transport kit](../experiments/shared/codex-252-rua-learned-command-fidelity/README.md#offline-transport-kit). Run `python -B -I -S check_transport.py verify` to recount the evidence. Use `measure` for your own independent request, decoded and applied seven-channel logs. It catches a change at the decoder even when a downstream step undoes it. It does not run a robot or certify physical success.

**Do changes to position and orientation interact?** [Run the four-arm test](../experiments/shared/codex-268-rua-motion-channel-factorial/README.md). The [offline kit / 中文接入](../experiments/shared/codex-268-rua-motion-channel-factorial/portable.md) takes one fixed command tape and four independently recorded pairs of decoded and applied values. Keep the gripper unchanged. A matching number of successes can hide losses on some starts and gains on others.

**Did feedback repair transport errors?** [Compare three matched paths](../experiments/shared/codex-269-rua-precision-feedback/README.md): native continuous commands, the original command tape over the changed channel, and the same controller running live over that channel. First count how many native successes the fixed tape actually lost. When that number is zero, the restoration rate is undefined. [Offline instructions / 中文接入](../experiments/shared/codex-269-rua-precision-feedback/portable.md).

**Bringing your own camera service?** [Run the role-isolation check](../experiments/shared/codex-248-rua-camera-conformance/README.md) before using a simulator or loading a policy. `python -B scripts/vla_diag_rua_camera_check.py` tests the reference services with generated pixels. Call `check_factory` on your own adapter to detect incorrect sharing even at the expected capture count.

Before a Direct versus Hybrid comparison, use the [fairness checklist](vla_diag_rua_fairness.md)
to separate action transport, sensor access, clock coverage and the independent judge.
[Check whether both writers left time to observe retention](../experiments/shared/codex-239-rua-followup-parity/README.md#standalone-examples).
The offline examples separate never reaching, reaching too late, losing the object during follow-up and losing it by the end.

For a real-time command integration, first [compare both writers at the same replan ticks](../experiments/shared/codex-188-rua-live-learned-handoff/README.md).
The example invokes a learned policy online in lockstep, not a deployment-speed test.
[Bind the judge to the user's final request](../experiments/shared/codex-225-rua-judge-target/README.md#check-your-own-completed-episodes) independently of the agent's chosen skill and its final declaration.
Then [check both directions of deadline disagreement](../experiments/shared/codex-223-rua-budget-parity/README.md#reproduce-or-audit-a-new-interface) on matched motion controls.

For **multiple simultaneous robots**, [bind the callback to its original question](../experiments/shared/codex-227-rua-reply-routing/README.md#integrate-on-a-trusted-host).
The standard-library example delivers a later submission first. Never assign an answer by arrival position, tick or identical input bytes.
Before testing an agent on several robots, [compare the same inputs in serial and on four simultaneous simulators](../experiments/shared/codex-229-rua-live-fleet-parity/README.md#verify-your-own-host).
Check each hand-back, both cameras and the motion stream. Keep time waiting for other simulators separate from inference.
When robots are independent, [send each answer as soon as its own inputs and response are ready](../experiments/shared/codex-230-rua-independent-dispatch/README.md#integrate-the-scheduler).
The four-way barrier is a stress control, not a requirement for evaluating a new agent.

Before claiming better **skill selection**, [count how often the two actual alternatives disagree](../experiments/shared/codex-250-rua-target-transfer/README.md#what-changed-on-the-248-primary-requests). Report both fixed skills, the one-winner denominator and the effect of misbinding the same feedback. The [portable reader](../scripts/vla_diag_rua_transfer.py) separates dispatch from execution; its target holdout applies to the text dispatcher only.

For **anonymous skill menus**, [test both assignments of the skill names](../experiments/shared/codex-251-rua-anonymous-skill-choice/README.md#swapping-the-skill-labels-changes-the-conclusion). Recode the feedback too. In the text-only 8B example the selected skill changed on 149/248 matched requests. [Freeze your answers before joining the physical alternatives](../experiments/shared/codex-251-rua-anonymous-skill-choice/README.md#test-a-different-upper-policy). Report both assignments, plus how often the selector picked the sole successful skill under **both**.

When **comparing two dispatchers**, [check whether the ranking survives reversing the skill labels](../experiments/shared/codex-253-rua-balanced-skill-dispatch/README.md#what-changed-when-the-labels-were-reversed). Compare the full panel with always using each skill. Keep a two-presentation rule separate: it costs more calls and can abstain. In the matched example only three of 248 requests offered a possible gain over the stronger fixed skill.

To measure the **physical cost of misrouting**, [compare paired continuations](../experiments/shared/codex-228-rua-crossed-physical/README.md#recount-or-use-your-own-pairs).
Swap only the decision, never the robot or the outcome. This requires actual evidence for each alternative at each return.

To distinguish **contact during hand-back from gripping**, [run the evaluator-side contact card](../experiments/shared/codex-214-rua-contact-geometry/README.md#inspect-your-own-hand-back).
It counts same-side pushes, opposing fingers and concurrent lift separately. Do not send this stream to a planner.

If a new request arrives during a skill, [check the instruction that produced each buffered action](../experiments/shared/codex-216-rua-revise-slide/README.md#use-the-guard-in-a-host).
Split blocks at the change. A fresh action ticket cannot make a cached old command current.

To check **which tool to call after a changed instruction**, [run the portable revision test](../experiments/shared/codex-217-rua-instruction-revision/README.md#evaluate-a-stateless-worker).
Keep the same original request, reverse the required action and swap menu bindings. `--by-intent` exposes always-stopping or always-continuing.

For a **full trajectory with no delegation**, [use the target-contact reader](../experiments/shared/codex-215-atlas-policy-contact/README.md).
It checks every tick and reports lift separately from finger orientation. Neither replaces the endpoint judge.

When the correct action depends on **what the skill is actually doing**, [run the live hand-back checks](../experiments/shared/codex-218-rua-visual-interrupt/README.md).
Keep each image pair fixed while reversing the request, then keep the request fixed while changing which package is being pushed. Count hand-backs, responses and eligible physical results separately.

To test a **new stateless supervisor** without saved images or commands, [rebuild the 64 two-view hand-backs and use the JSONL runner](../experiments/shared/codex-219-rua-rebuild-interrupt/README.md). These 128 questions test choice, not subsequent execution. The fixture worker always continues; its 50% accuracy is compatible with zero complete pairs.

To separate **naming the active package from acting on the request**, [compare each supervisor on the same image pairs](../experiments/shared/codex-220-rua-identify-or-act/README.md). Check both action directions and the number of missing responses before comparing the two conditional decisions. [Run both menus](../experiments/shared/codex-220-rua-identify-or-act/README.md#evaluate-a-new-supervisor) for a fresh supervisor or reuse a complete action run and request only the 64 package reports.

To test **acceptance after hand-back**, [recount the learned skill returns](../experiments/shared/codex-192-rua-learned-return-check/README.md)
or [run a supervisor on your own independently judged pairs](../experiments/shared/codex-193-rua-portable-return-panel/README.md).
A correct control transfer, a correct decision and physical success are separate outcomes.

To test **scene recognition versus following the request**, [cross both endpoint states with both requested states](../experiments/shared/codex-212-rua-state-goal-cross/README.md).
The stove example separates a change to the camera from a change to the instructions.
A worker can score 50% by ignoring the image or the request. Check both paired axes.

To ask **what to do next**, [try HOLD versus RETRY on your own returns](../experiments/shared/codex-198-rua-return-action-choice/README.md#evaluate-another-supervisor-on-your-own-returns).
A decision is not a rescue. Compare both [measured alternatives](../experiments/shared/codex-197-rua-reoffer-at-return/README.md)
from the exact same state, and count harmful retries as well as helpful ones.

For **a fixed sensor snapshot at hand-back**, [assemble only the authorized capture ticks](../experiments/shared/codex-206-rua-snapshot-assembly/README.md).
The standard-library helper returns a complete ordered packet or an explicit missing-channel receipt, not a substitute from the previous tick.

For a **stateful supervisor**, [run a sequence of observations, resets and identical decisions](../experiments/shared/codex-204-rua-episode-memory/README.md).
Use this protocol to distinguish a missed update from acting on the last episode's reading.
The host never reuses a previous decision. It reports missing-sensor behavior separately from physical success.

To check **out-of-order sensor delivery**, [compare the same two time-stamped events in both orders](../experiments/shared/codex-205-rua-sensor-arrival/README.md).
Use `reorder` before dispatch and `compare` on the two recorded ledgers. Report distinct inputs as well as calls.

For **one return or a sample not selected by success**, use the [label-free supervisor example](../experiments/shared/codex-203-rua-unlabelled-handbacks/README.md).
Use `--unlabelled` with `returns.json`; it asks HOLD / SAME / SWITCH without requiring a positive and a negative.
The standalone worker needs only Python. The output distinguishes physical histories from unique model queries.

To [test all six orders without selecting on outcomes](../experiments/shared/codex-237-rua-unselected-delegation/README.md), use the same `returns.json` with the six-order runner **instead** of the three-order runner. Charge all six decisions for a vote. A majority, a fallback and an invalid reply are distinct.

For **two supervisors**, [pair the original answers at each hand-back](../experiments/shared/codex-243-rua-matched-supervisors/README.md#which-supervisor-requests-more-retries). In 126 matched returns, one menu made 8B request 79 more retries than 2B, another made it request 44 fewer. Neither difference measures physical success. A portable recount requires only Python.

For a **deliberate one-success, one-failure contrast**, separate retrying from switching controllers with the [three-way menu and scorer](../experiments/shared/codex-200-rua-three-way-delegation/README.md#evaluate-your-own-supervisor).
Use `--three-way` throughout registration, scoring and dispatch. Provide all
[three measured branches](../experiments/shared/codex-199-rua-crossover-retry/README.md)
for every return, not just the supervisor's selection.
[Recount retry costs for both supervisors offline](../experiments/shared/codex-240-rua-retry-cost/README.md#recount-both-supervisors-offline). Two orders both get 25/46 but one selects 536 lower-level queries with no regression, the other 724 with one regression. Compare to HOLD from the same physical state.

For a fresh supervisor, [test all six tool orders](../experiments/shared/codex-235-rua-tool-order-balance/README.md#run-on-your-own-returns) **instead of** issuing separate three-order runs. Compare the same first option with each ordering of the other two. Use the always-first fixture to check the difference between a fixed action and a fixed position.

Then [fix retry counts within each returning controller](../experiments/shared/codex-232-rua-conditioned-delegation/README.md#recount-or-score-another-worker).
A high success count under an always-switch rule does not establish selective recovery.

For **two successive placements**, [check retention with your own event traces](../experiments/shared/codex-195-rua-retention-interface/README.md).
The scorer needs no external packages. Compare both orders before ranking a supervisor:
[the learned-skill control](../experiments/shared/codex-194-rua-ordered-learned-skills/README.md)
had 22/22 first placements at hand-back but no order that solved both.
On those same traces, [test whether caching completion at return would misgrade the final window](../experiments/shared/codex-271-rua-subgoal-cache/portable.md). No new motion is needed.
To distinguish later disruption from elapsed time, [compare an equal-duration hold](../experiments/shared/codex-196-rua-passive-retention-control/README.md)
and report both uninterrupted and end-of-episode retention.

## Start here: a process card for one external worker

```sh
python scripts/vla_diag_rua_process.py self-check
python experiments/shared/codex-167-rua-process-card/card167.py
```

Use the [process evaluator and standalone example](../experiments/shared/codex-167-rua-process-card/README.md)
to test routing, normal versus blocked release, reporting and changed goals.
`run` evaluates one stateless JSONL worker on three disjoint sets of questions.
`verify` and `score` reuse existing sessions; they do not call the worker.
The card separates **supplied** opportunities from those the worker reached
through its own choices. It does not assign a new goal the old declaration.
The text-and-aperture control passes every intent check without looking at
images; use the separate sensory controls when investigating vision.

## Two quick checks for a Hybrid report

Start from independent outcome labels. Recount the examples below without
inference, then substitute **your** registered pairs and terminal questions.
Use new output directories. The first measures [which outcomes were recoverable](../experiments/shared/codex-179-rua-tray-recoverability/README.md);
the second measures [recognition of identical outcomes under equivalent goals](../experiments/shared/codex-178-rua-equivalent-update/README.md).
These are two views of the same physical trials, not additional policy episodes.

```sh
python experiments/shared/codex-179-rua-tray-recoverability/card179.py --export rescue-example
python scripts/vla_diag_rua_rescue.py rescue-example/transfer.json
python experiments/shared/codex-178-rua-equivalent-update/card178.py --export observer-example
python scripts/vla_diag_rua_equivalent_update.py observer-example/transfer.json
```

To distinguish **when** the planner took over from **how often**, run the
[equal-takeover check](../experiments/shared/codex-186-rua-takeover-budget/README.md)
on the same verified release export. The two maneuvers must cost 40 ticks each,
with 20 direct ticks for a retry. Never substitute estimates for missing branches.

```sh
python scripts/vla_diag_rua_takeover_budget.py rescue-example/transfer.json
```

## Require a change of action from the image, not the wording

```sh
python scripts/vla_diag_rua_held.py self-check
python experiments/shared/codex-168-rua-held-object/card168.py
```

The [held-object probe](../experiments/shared/codex-168-rua-held-object/README.md)
uses two workspaces and no tool history or opening. Match the same layout
and receiver, change the package in hand, and require the correct answer on
both images for exactly the same instruction. Compare identification, action
selection and gray-image controls separately. Do not add these supplied
states to autonomous task counts. A separate [four-example visual control](../experiments/shared/codex-169-rua-object-prototypes/README.md)
checks whether the inputs contain usable differences, including front-only
and wrist-only breakdowns. The example labels are extra information, so do
not put this control on the zero-example leaderboard.

The [kitchen and study extension](../experiments/shared/codex-181-rua-tray-held-object/README.md)
uses the same questions with [opposite physical outcomes](../experiments/shared/codex-180-rua-tray-opposite-intents/README.md)
verified on each supplied grasp. Use `--tray` **before** the subcommand.
To reproduce the transfer counts from public answers without policy inference:

```sh
python experiments/shared/codex-181-rua-tray-held-object/card181.py --export tray-answers
python scripts/vla_diag_rua_held.py --tray score tray-answers/2b.json tray-2b.json
python scripts/vla_diag_rua_held.py --tray score tray-answers/8b.json tray-8b.json
```

To test your **own** worker, [rebuild the 36 tray camera pairs](../experiments/shared/codex-183-rua-tray-rebuild/README.md)
from standard assets and run `--tray run` with that packet directory. A new
worker supplies its own responses to the six gray controls. No archived
planner weights or private action recordings are needed.

After verifying the held-object run, use the [same-worker breakdown](../experiments/shared/codex-170-rua-name-to-action/README.md)
to check whether errors remain when both naming answers are correct. Compare
the original action answers with a fixed rule that abstains on disagreement.
The input is the existing transcript; this does **not** invoke the worker:

```sh
# Original main/living run:
python scripts/vla_diag_rua_held.py decompose "$WORK/held/answers.json" "$WORK/paired.json"
# Kitchen/study, using the public transcript exported above:
python scripts/vla_diag_rua_held.py --tray decompose tray-answers/2b.json tray-routed.json
```

## Is the planner using a tool report or is the host making the decision?

For a **new worker** that will also be tested with detector feedback, run the
[combined test](../experiments/shared/codex-185-rua-tray-report-reliance/README.md)
**instead of** a separate tray run. Its 654 questions already include the 222
baseline questions. `decompose` uses those same answers to evaluate a host
that implements the conditional decision itself. No second worker launch.

```sh
R=scripts/vla_diag_rua_reports.py
python "$R" self-check
python "$R" run "$PACKETS" report-run --worker python -I -u experiments/shared/codex-185-rua-tray-report-reliance/example185.py
python "$R" verify "$PACKETS" report-run
python "$R" decompose report-run/answers.json report-routing.json
```

The example unconditionally trusts a named report, even a misleading one.
It never uses the images to decide. Replace it with a trusted, stateless
JSONL worker and a new output directory. Do not relaunch a pending request.

## Only routing and feedback

```sh
python scripts/vla_diag_rua_joint.py self-check
```

The [joint evaluator](../experiments/shared/codex-141-rua-joint-interface/README.md)
asks each visible question once. It reports what the planner does on its own
route and what it would do given a correct route, with or without gripper
feedback. Use it for new deterministic JSONL workers. To run only one panel,
choose an interface below.

## Separate a change of goal from a change of interface

```sh
python scripts/vla_diag_rua_intent_format.py self-check
```

The [intent and format panel](../experiments/shared/codex-164-rua-intent-format/README.md)
uses the same hand-back and action descriptions for opposite user goals.
Try the worker example there to check both menu orders and two response
formats. An invalid tool request never becomes an executed action. The
[single-label comparison](../experiments/shared/codex-166-rua-single-label/README.md)
removes the unrequested labels. Use `--menu single` before the subcommand.
Keep both scores even if one interface is more favorable.

## Check a terminal observer independently

```sh
python scripts/vla_diag_rua_terminal.py self-check
```

The [terminal observer panel](../experiments/shared/codex-153-rua-terminal-cross/README.md)
asks four separate questions about the same front and wrist images. Fix the
images and change the goal; then fix the question and change the actual route.
Do not give the observer tool history or the simulator verdict. Always saying
`FAILED` gets 208/256 on the transfer questions, yet cannot verify even one
positive frame completely. Check balanced accuracy, all four answers per
positive frame and correct rejection when none applies. This is an extra
read-only diagnostic, not a replacement for the physical judge or an agent's
live report.

For a [same-trajectory comparison](../experiments/shared/codex-154-rua-report-alignment/README.md),
match the actual path and both camera hashes, then score the **requested**
goal. The isolated 8B judgment corrected four missed successes but introduced
three new false claims on 32 transfer conditions. Do not substitute the more
favorable answer, or give late declarations credit after the deadline.

To test reliance on tool history **without changing the goal or the robot's
actual path**, run `python scripts/vla_diag_rua_log_panel.py self-check`.
The [crossed-log panel](../experiments/shared/codex-158-rua-terminal-tool-log/README.md)
changes only the two displayed request names, with a common warning. In all
32 transfer conditions the 8B observer kept its answer across all four logs.
Only 20 remained correct: it missed 11 successes and made one false claim.
Report missed successes, false claims and answer switches separately.

## Run a full sequence of decisions

**Starting without an image cache?** [Rebuild and verify the evaluator](../experiments/shared/codex-139-rua-clean-rebuild/README.md)
from the standard assets. No prior command tapes, private predictions, GPU or
planner weights are required. To check only the published examples, use:

```sh
python scripts/vla_diag_rua_tree.py self-check
```

[Tree-40: connect a JSONL worker](../experiments/shared/codex-136-rua-interactive-tree/README.md)
starts before pickup and follows the choices through a destination update,
a normal or interrupted release and a final declaration. It uses a complete
[physical branch bank](../experiments/shared/codex-135-rua-physical-action-tree/README.md),
not fresh live rollouts. A fixed retry and an opening-dependent rule both
achieve 32/32 strict on transfer, but make the appropriate choice on **both**
sides of 0/16 and 16/16 pairs respectively. Neither rule uses vision.
For a [real-weight example](../experiments/shared/codex-137-rua-tree-real-worker/README.md)
recount the 2B worker using `python experiments/shared/codex-137-rua-tree-real-worker/card137.py`.
No inference or image files are needed to check its submitted decisions.

To compare hand-back decisions **without** pickup or destination errors,
[hold the route fixed and hide the aperture](../experiments/shared/codex-138-rua-missing-aperture/README.md).
On the 16 transfer pairs, the 8B selector's blocked strict count increases
from 9 to 16, yet its selective responses fall from 9 pairs to zero: it
retries even on every normal release. Blanking both images as well yields
the same choices. This is not a gain in autonomous recovery.

## Run one selector on the hand-back panel

```sh
python scripts/vla_diag_rua_selector.py self-check
```

This uses a fixed button, not a model. For your own stateless two-image worker,
[export, answer and score 136 distinct questions](../experiments/shared/codex-127-rua-handback-suite/README.md)
from six verified states. The scorecard separates a button preference, always
holding the package, reliance on tool history and correct decisions when only
the camera images change. Eight privileged preview questions are excluded.
The [RGB demonstration control](../experiments/shared/codex-128-rua-rgb-prototypes/README.md)
checks that each view contains useful cues. It has access to examples from
the other layout; it is **not** a matched zero-shot policy comparison.
For continuous commands, use the separate host checks below.

## Separate the agent from its tools

```sh
python experiments/shared/codex-131-rua-living-hybrid/card131.py
```

[Living-room Hybrid](../experiments/shared/codex-131-rua-living-hybrid/README.md)
recounts 40 real agent episodes on a second workspace. Compare the
[forced skills](../experiments/shared/codex-130-rua-stereo-transfer/README.md)
with the same skills under autonomous selection. The
[reference join](../scripts/vla_diag_rua_skill_join.py) checks whether the robot
executed the selected pickup, even if it was the wrong one. The independent judge
still checks the requested goal. Do not count tool abstentions as failed rollouts,
and do not use clean skill success as evidence of recovery under an intervention.
For that question use the [same-prefix interrupted trials](../experiments/shared/codex-132-rua-interrupted-rescue/README.md):
change only the final 40 ticks and keep wrong-package trials in the denominator.

To check the first decision separately, [cross the package name and destination](../experiments/shared/codex-133-rua-pick-word-cross/README.md)
on the **same image pair**. `python experiments/shared/codex-133-rua-pick-word-cross/card133.py`
compares both cameras, each camera in isolation and constant gray inputs. The
instruction names the correct tool, so even perfect accuracy does not establish
visual grounding. This is not another physical success rate.

To check whether a different first decision changes the final outcome, follow
[the matched continuations](../experiments/shared/codex-134-rua-first-view-continuation/README.md).
Only the initial planner view is changed. Keep the skill and subsequent views
intact. Count a shared path once, and do **not** cache across agents that also
carry memory, observation history, stochastic state or an active wall budget.

## Check long direct and delegated execution before running an agent

```sh
python scripts/vla_diag_rua_fixture.py --self-check
```

For **560-tick fixture tasks only**, the [opt-in continuous host](../experiments/shared/codex-157-rua-long-handoff/README.md)
keeps one clock, command budget and sensor cache across the hand-back at 280.
It tests direct/direct, direct/skill, skill/direct and skill/skill paths on
synthetic data. A returned grant is not a completed skill. The ordinary 280-tick
host still refuses a 560-tick request. Never restart it to get a second budget.
The [physical qualification](../experiments/shared/codex-156-atlas-actuated-quartets/README.md)
stopped on a simulator warning. The synthetic check makes **no claim** about
transport of real fixture tapes, long-task success or inference speed.

For a **new** physical comparison, [screen initial geometry](../experiments/shared/codex-159-atlas-workspace-geometry/README.md)
before dispatch. Matching seeds and initial joint values did not match the
robot-relative goal locations across work surfaces. None of the eight new
triples passed the stricter signed-contact test. No policy failure follows.

If the intended change of writer cuts through an action block, use
`python scripts/vla_diag_rua_midchunk.py --self-check`. The [dual-object
replay control](../experiments/shared/codex-160-rua-midchunk-handoff/README.md)
splits a 12-command output into four ticks before hand-back and eight after.
The new writer needs **its own authority and its own commands**. Only in this
fixed-command audit do both writers receive slices of the same recording.

## Recount published results locally

From the repository root with Python 3.10+, NumPy and Pillow:

```sh
python scripts/vla_diag_rua_audit.py
```

No simulator, images, model, plugin, network or GPU is needed. This verifies
public receipts and rebuilds the cards; it does **not** rerender sensors,
repeat inference or rerun the private no-render physics checks. A missing
receipt or a changed card fails the command. A ratio with no opportunities
is `NA`, not 0%.

| Question | What is counted | Evidence |
|---|---|---|
| Does it respond to an observed failure without needless retries? | Matched normal / interrupted releases under 2B prefixes. Intact, gripper-value swap and RGB masking are **inference only**. | [099: fixed decisions](../experiments/shared/codex-099-rua-atlas-release-feedback/README.md) |
| Does it reach and recover from the failure itself? | Every scheduled trial in each condition. Report correct pick and routing, actual intervention, target held, retries, physical outcomes and declaration errors separately. | [100: online execution](../experiments/shared/codex-100-rua-atlas-8b-live/README.md) and [031: reference](../experiments/shared/codex-031-atlas/rua_card.md) |
| Can the isolated result actually be compared to that trial? | Join by condition, then require both opportunities, identical action and state prefixes, views, opening, prompt and request. Report losses of coverage before agreement. | [101: matched audit](../experiments/shared/codex-101-rua-release-overlap/README.md) |
| Does an equivalent language history change recovery? | Same current goal, actual tools, opening and views. Compare the original and corrected instruction histories without replaying the robot. | [102: history contrast](../experiments/shared/codex-102-rua-equivalent-history/README.md) |
| Can it verify completion when the goal or the outcome changes? | Keep the evidence fixed and change the request, or keep the requested tools fixed and compare outcomes. Report both answers correct only on actual label flips, with unchanged labels separate. | [104: terminal contrasts](../experiments/shared/codex-104-rua-terminal-goal-check/README.md) and [policy-independent metrics](../scripts/vla_diag_rua_completion.py) |
| Does a frozen practice note improve action selection or just reporting? | Replay matched pickup and placement requests. Compare outcomes shown, outcomes masked and no note. Count declaration changes separately at identical physical ends. | [107: live release forks](../experiments/shared/codex-107-rua-frozen-feedback-recovery/README.md) and [paired scorer](../scripts/vla_diag_rua_recovery.py) |
| Does recovery transfer across objects? | Source object x practice outcomes shown/hidden. Count paired recovery, unneeded retries and claims at unchanged ends. These continuations share baselines with 100 and 107. | [111: matched sources](../experiments/shared/codex-111-rua-cross-object-practice/README.md) and [scorer](../scripts/vla_diag_rua_practice.py) |
| Is the runtime changing the test? | Replay the same continuous commands with direct or delegated ownership and repeated or cached reads. Check commands, simulated states, camera masks, hand-backs and costs. Not new model scores. | [112: runtime parity](../experiments/shared/codex-112-rua-hybrid-parity/README.md) and [host](../scripts/vla_diag_rua_hybrid.py) |
| Can these two groups be compared? | Check task IDs, observation and skill privileges, authority, practice, decision windows and timing evidence before computing a difference. | [113: 12 evidence groups](../experiments/shared/codex-113-rua-comparison-tracks/README.md) and [profile comparator](../scripts/vla_diag_rua_tracks.py) |
| Does the placement status change recovery or the final claim? | Change only one word in a verified historical motion receipt. Compare recovery, unnecessary retries and declaration changes for the same physical end. | [114: hand-back language](../experiments/shared/codex-114-rua-handoff-wording/README.md) |
| Can a controller resume after a failed delegation? | Four overlapping simulator processes. Reject double writes and stale grants, inject an early return and an over-budget final block, then prove actual resumption with unchanged physics. | [115: concurrency control](../experiments/shared/codex-115-rua-concurrent-handback/README.md) |
| Does the agent choose when to take over? | From pickup, compare a short alias and an explicit 7D vector for the same single direct override versus delegated retreat. Report actual writes, physical outcomes and claims separately. | [116: live takeover](../experiments/shared/codex-116-rua-live-takeover/README.md) and [command contract](../scripts/vla_diag_rua_takeover.py) |
| Would the other action have rescued the failure? | Check both final actions on the same physical prefix. Report fixed choices and missed rescues, not a new agent score. | [117: alternative outcomes](../experiments/shared/codex-117-rua-takeover-rescue/README.md) and [scorer](../scripts/vla_diag_rua_rescue.py) |
| Can a constant action or button pass the test? | At the same held state, change the latest instruction and reverse A/B assignments. Require verified opposite physical outcomes before counting both sides. | [118: release or retain](../experiments/shared/codex-118-rua-release-or-retain/README.md) and [paired judge](../scripts/vla_diag_rua_intent.py) |
| Does the planner still choose the right action when the button order flips? | Require both orders correct for the **same state and intention**. Count invalid pairs separately. [Score your own JSON](../experiments/shared/codex-119-rua-paired-planners/README.md). | [119: identical requests, two planners](../experiments/shared/codex-119-rua-paired-planners/card.json) |
| Can I generate the exact questions without old sensor or motion files? | Rebuild six Hybrid handovers from standard assets. Export only text and RGB; score complete, input-bound answers. A task-specific text rule gets 24/24, so do not report this as visual grounding. | [122: run a selector from scratch](../experiments/shared/codex-122-rua-rebuild-interface/README.md) |
| Can I change only the images and require a different action? | Same prompt, opposite release outcomes. Separate action bias, image and instruction switches, output validity, blank images and a privileged preview. | [123: visual switches and third-party scoring](../experiments/shared/codex-123-rua-visual-switch/README.md) |
| Did a malformed answer hide a useful choice? | Optional white-box diagnostic, not a repair to the free-generation score. On identical inputs compare next-token A/B scores and button-balanced action margins. | [124: fixed button versus fixed action](../experiments/shared/codex-124-rua-choice-readout/README.md) |
| Can a late, lost or duplicate reply move the robot twice? | Use a single host-side deadline. Distinguish confirmed ticks, unknown execution and physical steps left at hand-back. | [125: direct and delegated deadline checks](../experiments/shared/codex-125-rua-deadline-receipts/README.md) |
| Would a wrong tool history change the decision? | Keep the current photos and goal fixed while changing the historical request. Also switch photos with the **same displayed log word**. | [126: command-history interventions](../experiments/shared/codex-126-rua-command-history/README.md) |

The early online panels use related starts on **one** Atlas tabletop; the
later living-room controls use a separate workspace. Do not pool them.
The live policy selects bounded tools; it is not running generated programs.
The robot executes fixed-length chunks. The simulator pauses for inference,
so the recorded waiting times are not a real-time deployment score.

## Check direct control, delegation and hand-back

From the repository root, try a synthetic transport check (NumPy only):

```sh
python -m scripts.vla_diag_rua_hybrid self-test
```

It checks the 7D OSC stream byte for byte, including a two-tick tail,
revoked authority, masking, same-frame copy isolation and a new observation
at the final tick. This is **not** a simulator or policy score. To test a
compatible trusted host, import `self_test` and pass your own factory with
the [same interface](../experiments/shared/codex-112-rua-hybrid-parity/README.md).
Keep leases and callbacks out of the worker. Validate the physical stream and
separate sensor, skill and practice permissions before comparing real agents.

For a lossy adapter, check the [fixed-skill precision control](../experiments/shared/codex-142-rua-command-fidelity/README.md).
All 64 transfer trajectories changed at both tested precisions, yet not one
terminal success flipped. Record the original request, the transmitted action
and the command applied after any fault separately. Equal scores alone do not
establish faithful transport.

Also test **recorded learned commands**. In the [two-controller transport check](../experiments/shared/codex-252-rua-learned-command-fidelity/README.md#what-the-score-alone-misses), reducing the last 160 arm commands to 15 levels left both strict totals unchanged but swapped out 2 of 8 and 1 of 13 original successes. Report the paired losses and gains and check what happened *after* a successful hold. This is fixed-command replay, not a closed-loop agent score. Recount it with `python -B -I -S experiments/shared/codex-252-rua-learned-command-fidelity/independent252.py`.

Check sensor age independently of speed. `python scripts/vla_diag_rua_sensor_age.py self-check`
uses a worker that only reads the displayed opening. The [sensor-age guide](../experiments/shared/codex-171-rua-handoff-freshness/README.md)
shows how to reject stale deliveries, use a registered delay for one channel,
and score your own worker with and without a current view of the release.
To also test disclosure of the actual capture tick, run the [combined sensor
audit](../experiments/shared/codex-173-rua-opening-timestamp/README.md) **instead**.
It shares 60 inputs across both panels and reports two separate results.

For deadline-limited tests, create a [CommandWindow](../scripts/vla_diag_rua_deadline.py)
before the first read, issue one ticket per action block and recover missing
acknowledgements with `status`, not another command. Check `availability()`;
physical steps can remain after the shared wall budget is spent. See the
[controlled CPU comparison and minimal adapter](../experiments/shared/codex-125-rua-deadline-receipts/README.md).

If the protocol permits a final observation, use `read_final` after the last
confirmed tick. It does **not** restore write permission or reset the timer.
Apply camera interventions before serving a cached frame and log requests,
captures, delivery and clock expiry separately. In the [14-second camera
control](../experiments/shared/codex-147-rua-camera-budget/README.md), caching
reduced the median paired wall cost by 49.0% on transfer, with **no change**
in timeouts. This compares host workloads, not inference or model scores.

If the protocol also charges the **agent’s answer**, start with a
[DeclarationWindow](../experiments/shared/codex-149-rua-declaration-clock/README.md)
instead. It issues at most one complete terminal camera bundle and accepts at
most one reply on the original clock. In the archived 8B living-room transfer
panel all 32 control intervals were shorter than the 14 simulated seconds,
but adding the separately measured final phase took **21/32** to at least
14 seconds. This is a lower bound from two recorded intervals, not a timeout
rate or a deployed Pace measurement.

For a live deadline, the [paired 8B test](../experiments/shared/codex-150-rua-live-budget/README.md)
uses a supplied correct route and fresh recovery and reporting calls. Caching
changed timely declarations from 2/8 to 8/8 without changing any of the eight
recovery choices. The agent still called five of six cached physical successes
`FAILED`. Report [timing and declaration quality](../scripts/vla_diag_rua_timed.py)
separately. Keep truncated physical outcomes unknown; don't compare the two
conditional success fractions as if the completed subsets matched.

### Measure the decision to take over

1. Log the executed interval, tick count and owner at return. Keep
   `outcome=unverified` until the independent terminal check. Do not use a
   controller status string, or a model's `done()`, as the physical label.
2. Publish the exact command syntax, admitted values and token budgets.
   Count attempts, rejected vectors and actual direct writes separately.
   A valid delegation is not a failed attempt at sending a vector.
3. Pair a normal release with an interrupted one. Count an opportunity only
   if the earlier routing and common prefix are verified and the target is
   actually held on the interrupted side. Keep every trial in overall SR.
4. Compare both constant choices to the agent. Report successes **and**
   whether the agent avoided unnecessary intervention on normal releases.
   Alternate actions are conditional diagnostics, not additional episodes.
5. If one action works everywhere, add an opposite-intent control rather
   than penalizing that action after seeing results. Verify both outcomes
   without a model first. Then vary both the request and the button order.
   Report the individual, paired and order-invariant results separately.

## Try or implement a policy

**Practice, history and route choices without a simulator.** Run the
[response tree example](../experiments/shared/codex-031-atlas/RUA.md) before
supplying a new stateless worker. It describes the wire format, private views,
practice budget and frozen-note pin. A tree lookup is not a new physical trial.

```sh
python scripts/vla_diag_atlas_rua_tree.py self-test
python scripts/vla_diag_atlas_practice_card.py --check
```

**Live bounded-tool interface.** Start from the [example policy](../experiments/shared/codex-100-rua-atlas-8b-live/worker.py)
and the [local host](../experiments/shared/codex-100-rua-atlas-8b-live/online.py).
Run the process test with synthetic views to see all three action receipts and
completion, failure and invalid-declaration handling:

```sh
python -m unittest discover -s experiments/shared/codex-100-rua-atlas-8b-live -p test_online.py -v
```

1. Negotiate only authorised keys. For this local profile, obtain the two RGB
   views and description atomically via `read(..., encoded=True, capture_ref=True)`.
   Resolve the two image attachments by their item indices, not their position
   in a dictionary. Never supply a goal predicate, hidden intervention or score.
2. Keep the observation reference attached to each tool request. The host
   checks that the model got the actual frame and the executed action matches
   the decision. Read back execution status, then obtain a fresh view.
3. Record model input/output tokens, attempts, blocking time, executed control
   steps and simulation time. Separate final declaration time. A `done()` is
   a prediction: record the independent terminal check and their intersection.
4. Use [the IPC boundary](../experiments/shared/codex-060-rua-aspire-worker-ipc/README.md)
   for **trusted** workers. A child process is not a security sandbox. For a new
   policy, register a new identity, model gate, schedule and output directory;
   the 100 runner intentionally rejects a changed worker or checkpoint. Never
   relabel an old trial or run an untrusted program with the evaluator's access.

### Separate reading a skill from using it

Log the inherited version and recheck the content digest on every read. Bind
the note to the actual request, not just the task manifest. Freeze on data
disjoint from the exam starts, include failed attempts and give the worker
no exam outcome. Compare against both no note and the same note without
feedback. Keep the two questions separate:

* With identical physical prefixes and public inputs, did the action change?
  If so, did that recover an actual failure or cause a needless retry?
* With the same legal action, final state, views and tool history, did the
  completion answer change? Report both helped and harmed cases.

`Recovery` and `compare` in the [paired scorer](../scripts/vla_diag_rua_recovery.py)
work on your own checked episodes. See the [example binding](../experiments/shared/codex-107-rua-frozen-feedback-recovery/card107.py).
Condition keys and state digests are evaluator-only data. A matched suffix
experiment is not a complete autonomous episode or a new scene.

In the [matched 8B example](../experiments/shared/codex-107-rua-frozen-feedback-recovery/README.md),
showing the eight practice outcomes instead of masking them increased verified
DONE from 4 to 8 of 32 **without changing a single strict result**. Of ten
changed declarations at identical ends, four corrected misses and six became
false positives. Always show physical success and false declarations next to
verified DONE. The original no-note agent had seven successful recoveries;
neither note arm retained them. Practice contained no successful retry example.

## Connect the official plugin separately

The [official ASPIRE adapter](https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/policy-library/aspire/)
exposes `Policy(BasePolicy)` and a Worker that writes program blocks. The
[three protocols](https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/protocols/)
distinguish no practice, target practice, and prerequisite-only practice.
The local examples above implement a **subset of the concepts**, not a
drop-in replacement for the RoboRSIBench runtime or its model gateway.

1. Obtain a verified RoboEvolve `plugin/RoboRSIBench` checkout with
   `policy/aspire/` and its nested `upstream/` at `fa00f0ef2bc1d91d594b9aa502c22133c9f538f7`.
   The NVlabs upstream alone is not that plugin. Keep weights and outputs
   outside the policy tree. From this repo, replace the example paths and
   run the static check; it neither starts services nor incurs model charges.

   ```sh
   python experiments/shared/codex-086-rua-roborsibench-aspire-docs-conformance/roborsibench_aspire_docs_conformance.py --policy-root /path/to/plugin/RoboRSIBench/policy/aspire --protocol transfer --phase exam --scene supermarket --target B1 --run-output /path/to/fresh-output
   ```

2. Verify the [policy snapshot](../experiments/shared/codex-049-rua-aspire-policy-preflight/README.md),
   SAM3 and Contact-GraspNet health, approved **gateway budget** and the actual
   `plan` before `run` and `inspect`. The `--phase` above is audit metadata;
   it does not select an Exam-only official run. Practice resets consume budget;
   only practice can revise and consolidate. Freeze skills before Exam, use a
   fresh worker per seed, and distinguish delivery, reading and execution.
3. Apply hidden conditions **before** composing tools. A mask on an outer
   camera call alone can leave segmentation with the original image. Check
   [nested reads](../experiments/shared/codex-097-rua-aspire-cap-boundary/README.md)
   and [real two-camera transport](../experiments/shared/codex-098-rua-native-frame-ipc/README.md)
   again on the actual plugin, including its service paths.
4. Save one [normalised receipt](../experiments/shared/codex-090-rua-aspire-run-evidence-normalizer/README.md)
   per episode. The [process card](../experiments/shared/codex-091-rua-aspire-diagnostic-card/README.md)
   and [API ledger](../experiments/shared/codex-092-rua-aspire-api-ledger/README.md)
   expose observed behaviour and usage, not physical labels. Require an
   independent checker and CPU replay of the same trajectory before scoring.

The proposed first pilot is Transfer / supermarket B1 / Exam, two seeds ×
clean or vision occlusion. This tests wiring only. For a transfer comparison,
match the same Exam tasks, seeds, conditions, budgets and services across
Zero-shot, Direct and Transfer. Do not pool Playground trials, substitute a
`report.json` score or count the pilot as proof of generalisation.
