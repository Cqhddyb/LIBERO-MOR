# Hybrid control: compare like with like

**Did the hosts start from the same state?** The [two real tool-agent tracks](../experiments/shared/codex-506-core-reset-witness/README.md) agreed at all 39 conditions, but only seven native **Core** runs matched them at every condition; three matched none. There are 24 distinct starts. [Check the first reset without a model](../experiments/shared/codex-507-core-settling-trace/README.md) before blaming either actor. This does not establish native Pace parity or equal control permissions.

**Can a valid-looking frame come from another episode?** The [multi-session camera check](../experiments/shared/codex-505-rua-camera-origin/README.md) tests acquisition identity, not just the capture tick and pixel hash. It rejects 32 equal-content substitutions that content checks alone cannot distinguish. Run `python -B -I -S scripts/vla_diag_rua.py example camera-origin --text` for the offline controlled substitutions, or use `camera-origin-audit` on your own records.

**Does the old skill still write after cancellation?** [Receiver-side revocation check](../experiments/shared/codex-499-rua-drawer-revocation/README.md) compares holds with the same number of obsolete commands. All 60 scripted trials acknowledged the hand-back on time. In the 8→4 cm changes, 20 stale writes exceeded the new maximum *before* direct control resumed in all six cases. Shorter leaks did not change strict success. Report protocol compliance and task success separately.

**Need to tell a missed delegation from a weak skill?** Use [three real executions per request](../experiments/shared/codex-375-rua-visual-triad-card/README.md). The [96-episode example](../experiments/shared/codex-374-rua-visual-triad/README.md) separates changed writers, changed commands, corrected selection, task rescue and loss. Both actors pay their actual costs in all three arms. It uses one front frame **per episode** and a fixed feedback return, not the per-tick camera protocol below.

**Choose the evaluator before comparing results.** A supervisor choosing fixed skills can [audit its 16-position pilot](../experiments/shared/codex-366-rua-process-report/README.md) and distinguish an issued retry from a completed, matched repair. A direct writer and a delegating writer instead need the [four-permission Open Control protocol](vla_diag_rua_open_control.md) and [both actors' real wait charges](../experiments/shared/codex-345-rua-hybrid-budget/README.md). An [absolute joint-position segment](../experiments/shared/codex-364-rua-motion-audit/README.md) can diagnose tracking or extra settling ticks, but cannot supply a task verdict. Never pool these three denominators.

**Start with a CPU-only audit:** `python -B -I scripts/vla_diag_rua_fairness_audit.py`
rebuilds the [live deadline, per-role camera, concurrent host, and official Worker evidence](../experiments/shared/codex-360-rua-fairness-audit/README.md).
The [official ASPIRE IPC example](../experiments/shared/codex-359-rua-aspire-wire/README.md)
uses fixed coding replies and a non-actuating two-endpoint sink. It is not a scored policy.

**[单主臂实测 / One arm, two fingers](../experiments/shared/codex-363-rua-single-arm-settling/README.md)**：正式 ASPIRE Worker + 固定程序 + MuJoCo 伺服台。一个预定控制拍实际占用了 11 拍；另一例工具返回 OK 时指端仍差 32.55 mm。单列计划拍、实际拍、工具返回、夹爪到位和任务裁判，不把它们相互替代。这不是 LIBERO 抓放成绩。

**[Audit your own actuator log](../experiments/shared/codex-364-rua-motion-audit/README.md)**: `python -B -I -S scripts/vla_diag_rua_motion_audit.py --input segment.json`. Compare planned, written and measured absolute positions. Use `--example fingers` to see the input or `--published` to recount all four probes. No GPU or simulator needed.

**Can both paths deliver the same controls during object contact?** Use the [paired transport check and example](../experiments/shared/codex-368-rua-contact-parity/README.md) after the single-trace check. In two matched MuJoCo replay pairs, all 560 same-tick front inputs matched across paths, and both 30-tick delegations ended during contact. Camera service alone took 38.0% of the control wall. This is a seven-channel scripted OSC calibration, not a learned policy score, autonomous hand-back or continuous-physics Pace test.

## Two different learned proposals, one permission bit

For a **single initial visual decision and one optional delegated prefix**, use the [paired authority card and host export instructions](../experiments/shared/codex-370-rua-paired-diagnostic-card/README.md). The [published host](../experiments/shared/codex-369-rua-alignment-authority/README.md) charges for both actual proposals in both modes. It is a separate one-look control track, not the per-tick or four-permission profile. Recount the card with:

```sh
python -B -I -S scripts/vla_diag_rua_authority_card.py --example --verify experiments/shared/codex-370-rua-paired-diagnostic-card/kitchen
```

**Check whether either proposal can solve the task before ranking the supervisor.** Eight initial slot choices improved, yet strict and low-impact success were 0/46 in both arms. The [forced-grant diagnostic](../experiments/shared/codex-371-rua-forced-grant-envelope/README.md) filled only 24 unobserved physical branches and found no strict success available through either choice. Of 43 correctly selected specialist slots, 20 reached the intended depth for at least 20 consecutive samples; none stayed there for 20 samples with release and support. This is evidence about these proposals and their execution, not a model leaderboard or a new family of tasks.

**A hand-back is not necessarily a takeover.** The [paired control-path card](../experiments/shared/codex-405-rua-paired-path-card/README.md) checks every hand-back against the next actual writer. In [one matched transfer example](../experiments/shared/codex-405-rua-paired-path-card/example/report.html), 160 grants ended, but only 16 were followed by upper-level commands; 12 of those transitions occurred during contact. All 16 requests matched in both paths. This checks delivery, not autonomous recovery or a speed advantage.

**Audit the quality of control after return.** Run `python -B -I -S scripts/vla_diag_rua.py example recovery --text` for [a matched live intervention and alternative continuations](../experiments/shared/codex-460-rua-recovery-dose/README.md). Track strict rescue and normal harm separately. Returning a skill block, switching writers on schedule, detecting insufficient progress and actually recovering are four different events. A successful audit-only branch does not count toward an agent's reachable score. Use the separate [manifest-driven reader](../scripts/vla_diag_rua_recovery_menu.py) only after validating the same decision prefix, budget, delivered actions and independent physical outcomes.

**Test both senses of a feedback question.** In the [progress vs sufficiency crossover](../experiments/shared/codex-461-rua-progress-sufficiency/README.md), both “enough” and “not enough” received affirmative answers at every matched handback. Both mapped to 16/32 successful continuations, with opposite choices. Require the same sensor bytes, a registered polarity-to-action rule, harm on normal inputs and rescue on impaired inputs. Report the fraction of requests that pass both conditions under both wordings. Do not turn the best phrasing or a lookup into live success.

## External Open-RUA Hybrid adapter gate

For a third-party `policy.py` / `Policy(BasePolicy)` adapter, run the
[Open-RUA Hybrid execution conformance gate](../experiments/shared/codex-358-open-rua-hybrid-conformance/README.md)
before collecting physical RUA trials. It is the execution-facing complement
to the older host checks: it requires one fresh camera read shared by brain and
cerebellum, continuous full-body actions, explicit brain→cerebellum delegation
and cerebellum→brain hand-back, and an end-to-end acquisition + inference +
dispatch clock. Playground `revise`/`repeat` and Exam append-only behavior are
kept separate, and `unknown_execution` is terminal and non-scoreable.

This gate is **not** an ASPIRE score and does not certify a model. The physical
checker and CPU/no-render replay remain the admission gates. Direct versus
Hybrid must still be issued as matched cells with the same task, initial state,
permissions, schemas, revisions, camera policy and wall budget.

[Reproduce all four-table controls or audit your pilot](../experiments/shared/codex-328-rua-tabletop-audit/README.md) · [Earlier transfer panel](../experiments/shared/codex-314-rua-live-report/README.md) · [How to run your own supervisor](vla_diag_rua_quickstart.md)

**Compare questions separately from sessions.** In the [paired CPU pilots](../experiments/shared/codex-330-rua-tabletop-paired-peers/README.md), the first inputs matched throughout. Only 7/16 second requests had identical packets and tokens; six saw different images and three were 8B only. All 16 starts still count for completion. Check the distribution of reported bins and the overlap of two wrong readings with successful commands, not just aggregate location accuracy.

**Check both issued and unissued actions.** In the [physical abstention test](../experiments/shared/codex-326-rua-return-smoke/README.md), the host returned 24/24 blocks on time, issued none of the other 24 and kept all 16 positions. A refusal is not a timeout. Count only executed ticks and do not assign a terminal verdict to a truncated path. The test has no participant score.

**Report actual waiting even when simulation runs faster than wall time.** [Nine verified blocks, no answers required](../experiments/shared/codex-335-rua-clock-accounting/README.md) took 3,024.164 s of control for 6,048 simulated seconds, yet response blocking consumed 611.382 s (20.22% of control). Counting manager time including independent replay changes simulated / wall from 2.000 to 0.842 without changing the policy. State the scope and never infer latency or deployment success from this ratio.

**Reconcile the clock before comparing scores.** The [single-ledger reader](../experiments/shared/codex-312-rua-live-card/README.md#add-durations-only-within-their-parent) checks every returned block and separates camera work, response blocking and other host time at both decision points. Missing instrumentation is not a zero cost.

**Label the state at the return tick.** [Four-table controls](../experiments/shared/codex-317-rua-tabletop-handback/README.md) finished in both directions on 164 resets but had opposed confirmed placements at hand-back on only 162. One-second-old physical labels all matched; this does not prove old pixels or decisions were interchangeable.

**Recheck the task after changing the motion interface.** In a [four-reset precision pilot](../experiments/shared/codex-325-rua-block-fidelity/README.md), changing just the six motion channels after the first hand-back from float32 to 15 levels changed strict finishes from 14/16 to 10/16 with the same decisions. The number of same-instruction pairs that required switching changed from 6/8 to 1/8. These are fixed commands, not a replanning agent.

**Can a host reuse a frame?** In the [four-table camera audit](../experiments/shared/codex-318-rua-tabletop-frames/README.md), all 984 same-tick dual rereads matched. One-second-old labels matched across all 328 branches, yet neither camera was identical on any branch (2.07% of front and 16.57% of wrist pixels changed). Reuse the rendering context, not an old observation. This is a fidelity check, not a model or throughput result.

**Can words alone score well?** A [rule committed before opening the target outcomes](../experiments/shared/codex-324-rua-text-baseline/README.md) used only the instruction and finished 384/640 positions strictly. It passed both starts on 69 pairs but none of the 57 that required switching. Its 69-position advantage over waiting became a five-position deficit with transport evidence. Use the same physical controls and endpoint before attributing success to visual feedback.

**Keep retry volume fixed.** [Exchanging which instruction triggers the retry](../experiments/shared/codex-327-rua-intent-exchange/README.md) while holding the number of retries at 154 changed strict finishes from 384 to 248 of 640. Both allocations ignore the images. This checks allocation, not live speed or grounding.

**An endpoint tie can hide opposite physical results.** In the [remaining four-table controls](../experiments/shared/codex-319-rua-tabletop-controls/README.md#remaining-160-resets-an-endpoint-tie-hides-266-reversals), waiting and retrying each succeeded strictly on 313 of 636 confirmed starts at the requested second destination. Retrying repaired 133 and broke 133. With the four unconfirmed positions retained, the totals were 315 and 314 of 640. These are matched skill controls, not an agent comparison.

The [32 matched physical controls](../experiments/shared/codex-319-rua-tabletop-controls/README.md) also show why judge and skill matter: six of eight pairs required switching for strict completion, four for transport-witnessed completion. This pilot uses only one object pair, not a population estimate.

**Do not blame a planner for an unavailable skill.** Of 305 strict misses in the [boolean transfer run](../experiments/shared/codex-323-rua-decision-limits/README.md), 190 had no success in the four physical controls. On 114 other positions both routes failed after the observed first decision. Only one remaining miss could be fixed by changing the second reply. This is a limit of the measured continuations, not evidence that a new low-level controller would fail.

**Separate a successful pair from a necessary switch.** [Matched skill controls](../experiments/shared/codex-313-rua-required-switch/README.md) identified 44 same-instruction pairs where only waiting on a correct delivery and retrying a wrong delivery could pass strictly at the requested second route. Both participants achieved 0/44 despite correct second routes on all 44 pairs. Retain all 292 pairs for the unconditional task rate.

**Match inputs only until the first divergent decision.** [Two live interfaces](../experiments/shared/codex-311-rua-live-interface-pairs/README.md) matched at tick 280 in all 584 positions. None followed the same branch to tick 560. Count 117 strict losses and 115 gains, not just the net loss of two; do not label the three later reply changes as disagreement on identical images.

**Can a bad answer reach the robot unchanged?** In the [live tabletop qualification](../experiments/shared/codex-321-rua-tabletop-live/README.md), the host delivered all 48 blocks and preserved all eight deliberately incorrect second destinations. All 16 continuous paths and verdicts matched a separately sealed reference. These were scripted answers, not an agent score.

**Separate return integrity from recovery quality.** [Named skills at two live returns](../experiments/shared/codex-309-rua-named-skills/README.md#transfer-every-delivery-was-retried) returned 1,751/1,751 issued blocks on time. Yet the supervisor retried all 291 correct and all 291 wrong initial deliveries. Recovering 113/113 demonstrated opportunities does not establish selective recovery. Of 279 lost action witnesses against waiting with the same second destination, 163 still finished strictly. The separate incomplete development run has no full score.

**Check an actual two-return run.** [Live 8B result and independent recount](../experiments/shared/codex-300-rua-live-split/README.md): 583/584 second destinations correct but 0/113 recoverable errors repaired. One tied reply stopped the episode; all 584 positions remain in the denominator. [Use the same interface with your worker](../experiments/shared/codex-301-rua-live-entry/README.md).

**What does a no-retry decision mean?** [Rebuild a controlled first placement, not a canned final answer](../experiments/shared/codex-301-rua-live-entry/README.md). Hold the language fixed across two first attempts. After 280 ticks check whether the first object is actually in the requested container; after 560 ticks supply fresh images and ask about the second. Report whether a retry would have helped at the *same second destination*, not just whether the final score beat the original plan. An explicit refusal spends its budget and stays in the denominator. A timeout with a delivery in doubt is not a valid scored trial.

**Did an always-hold agent produce identical scores?** [Compare raw retry preferences on crossed placement and language pairs](../experiments/shared/codex-304-rua-paired-readout/README.md). On 190/290 resolved same-instruction pairs the preference for retry was lower on the wrong placement. Do not infer constant scores from constant actions or change the threshold after seeing outcomes. A worker without comparable scores can still report paired behavior.

## What to check before attributing a gain to an agent

Keep the initial state, user intent, skill weights, decision boundaries, observation permissions, judge and clocks fixed. Change one interface rule at a time. For a planned interaction, include each single change as well as the joint change. Report individual wins **and** losses on the same requests. Use the checks below to decide what evidence is missing, not as a score for the host.

| Question | First control | Required evidence from the new host |
|---|---|---|
| Do both writers receive the same allowed input and preserve the same command? | [Writer switch](../experiments/shared/codex-160-rua-midchunk-handoff/README.md), [action bytes](../experiments/shared/codex-252-rua-learned-command-fidelity/README.md) | Input after preprocessing; requested, decoded and applied values, including signs and the first difference. A matching endpoint is insufficient. |
| Does every grant return **and** deliver its actions? | [Grant identity](../experiments/shared/codex-259-rua-handback-obligations/README.md), [delivery](../experiments/shared/codex-261-rua-grant-delivery/README.md) | Obligations by episode and grant, due and actual return tick, confirmed ticks and time left. An unknown in-flight result is not permission to resend. |
| Does a faster camera merely leave more decision time? | [Role-specific camera](../experiments/shared/codex-247-rua-role-camera/README.md), [scheduled trials](../experiments/shared/codex-256-rua-scheduled-outcomes/README.md) | Match pixels, permissions and timestamps first. Report equal-work wall times separately from completed and timely trials at a fixed deadline. |
| Can parallel instances influence one another? | [Session isolation](../experiments/shared/codex-249-rua-interleaved-hosts/README.md), [serial vs concurrent](../experiments/shared/codex-229-rua-live-fleet-parity/README.md) | Per-episode frame, action, return and state identities; include a reused slot with a fresh session ID. A throughput number does not test isolation. |
| Who decided the task was complete? | [Judge conformance](../experiments/shared/codex-263-rua-judge-conformance/README.md), [bystander motion](../experiments/shared/codex-267-atlas-tabletop-witness/README.md#why-a-bystander-displacement-check-matters) | Compare physical outcomes against the final **user** goal independently of the chosen tool and agent declaration. Measure bystander pose over the full episode, not just finger contact. |
| Which decisions remain reliable under perturbation? | [Joint coverage](../experiments/shared/codex-266-rua-update-release-coverage/README.md) | Paired success for each intervention, all conditions per request and both objects at a start. Do not replace a missing condition with another run. |

**Does the answer follow the state or the tool label?** In the [paired-coding control](../experiments/shared/codex-306-rua-return-probes/README.md), changing which boolean meant retry changed the number of proposed retries from 0 to 326 on the same 584 inputs. Of these, 138 requested another move on an already correct placement. Log both codes and invalid answers separately, test opposite goals on identical images, and distinguish proposed retries from executed repairs.

**Count subqueries, not just returns.** The [serial two-question bridge](../experiments/shared/codex-316-rua-composed-live/README.md) asks twice on one fresh observation and passes the next return back to the participant. Two returns can cost three model calls. Keep inner waits inside the outer blocking interval; do not charge or credit extra physics time. The [stateless peer auditor](../experiments/shared/codex-320-rua-composed-peer/README.md) checks the worker receipts and synchronized service time inside each inner wait.

**Do two simpler questions fix it?** [The composed rule](../experiments/shared/codex-315-rua-composed-router/README.md) got both first choices right under both answer mappings on 37/107 required switches, versus 0/107 for asking whether to retry. But the two readings cost more, two wrong bins can cancel, and the matched witnessed total still fell below waiting. Do not substitute a prescribed second route for a participant decision.

**Would the extra move help?** Use [paired retry utility](../experiments/shared/codex-308-rua-retry-utility/README.md) only with matched physical continuations. At fixed second-object routing, 133 proposed retries lost action evidence relative to holding, but 80 of those still met the final strict goal. Count task failure, unverified action and invalid response separately. This lookup is not live evaluation.

**Can the task be solved by eliminating the familiar object?** In a [controlled partial audit](../experiments/shared/codex-297-rua-target-exclusion/README.md), a router that cannot distinguish any two unfamiliar instructions still solved both requests on 27/31 mixed views. Include two withheld targets and two supervised targets, swap the instruction without changing the frame, and report both-requests-correct separately from per-request success. Audit actual supervision, camera refusals and skill feasibility before interpreting a difference.

**Can the tool carry the container instead of the target?** Record contact with each body, relative motion during the grant, and support at the end. In the [container-motion audit](../experiments/shared/codex-294-rua-receiver-motion/README.md), three development passes carried the basket without a confirmed grasp of the object. On transfer, none of the 113 strict recoveries did. Keep the original endpoint and the action-specific witness side by side. Carrying a container is not a violation if the task allows it.

**Right tick, wrong preceding grant?** In a [deliberate hand-back camera fault](../experiments/shared/codex-299-rua-return-camera/README.md), the same 116/584 witnessed finishes in aggregate masked 11 gains and 11 losses and erased all seven successes on both first placements. Bind a post-permission image pair to the session, returned grant, state, command history and camera profile before use. A matching batch histogram or success total cannot certify delivery.

**Does the supervisor choose a retry, or just a letter?** Rotate the same four tools; compare semantic actions, not the emitted letters. In [two measured supervisors](../experiments/shared/codex-296-rua-explicit-recovery/README.md#all-four-menus-no-best-order-selection), 8B requested 102 retries on 584 fresh hand-backs in one order and none in the other three. That one order recovered 22 witnessed outcomes but lost 186 against keeping the original assignment. Record rescues and losses on the same prefixes and separate invalid replies from executed actions. Test stale images without changing the physical clock.

**Can the available skills even pass both cases?** In the [explicit recovery control](../experiments/shared/codex-296-rua-explicit-recovery/README.md), only 107/292 instructions had a witnessed solution on both first placements. A rule that ignored the images and simply routed the second object as requested earned 280/584 individual finishes but zero paired successes. Keep the full denominator and publish the paired physical ceiling beside it. Do not rank vision by counting unreachable outcomes as perception errors.

**Which reported mistakes could the skill actually repair?** In a [matched 42-second control](../experiments/shared/codex-293-rua-split-repair/README.md), reversing both placements recovered 113/291 wrong deliveries but would lose 280/291 when the initial placement was right. With [the original first selections](../experiments/shared/codex-295-rua-report-to-repair/README.md), the 8B forward supervisor reported 22 stable basket mistakes and exactly 22 were repairable. Only **two** were the same cases. Compare interventions on matched prefixes under the same clock, including losses on correct deliveries. A supervisor report alone is not evidence of recovery.

**Did the gripper move the object or its container?** In the [development recovery control](../experiments/shared/codex-294-rua-receiver-motion/README.md), three of six strict finishes after an attempted correction involved carrying the basket with the item inside, without a confirmed target grasp. Only two showed a conflicting end predicate. [Measure both bodies](../experiments/shared/codex-294-rua-receiver-motion/portable.md) independently, preserve the original score and state whether carrying the container is allowed. Do not pass these measurements to the agent.

**Can the decision channel express every action?** A successful A-only handshake does not test B, C or D. Run the [four-response controls](../experiments/shared/codex-292-rua-feedback-controls/README.md) before comparing new workers. Report direct-letter coverage, action mapping and text-state decisions separately. Keep mapping order fixed across participants and retain ties and abstentions. On the [measured hand-back panel](../experiments/shared/codex-290-rua-feedback-guard/README.md), reversing the menu made the 8B worker let no wrong placements through, yet it requested review on every wrong-bin case and would have interrupted 278/280 successful continuations. Do not reward a blanket stop as error recognition.

**Does a seed identify a frame?** No. In the [recorded two-layout fault injection](../experiments/shared/codex-286-rua-frame-archive/README.md), caching by scene and seed delivered stale front and wrist views on 584 of 1,168 requests in one menu, yet the recorded correct count moved from 585 to 584. Verify both camera byte digests at the actual handover, not just answers or scores. This control does not describe a failure in the original evaluation.

**When did the skill return?** In [126 changed continuations](../experiments/shared/codex-279-rua-early-return/README.md), every grant returned and every stale write was refused. Ending the skill on its first confirmed opening command lost 14 strict endpoints and gained two across the two recorded sources. Neither gain preserved a prefix already at strict. An evaluator-only timing control avoided three late losses. Separate protocol compliance, whether the task had actually been achieved at return, and retention through the original budget. Never use the evaluator trigger as agent input.

**Does extra follow-through repair a premature stop?** [A fixed one-second delay](../experiments/shared/codex-280-rua-one-second-grace/README.md) restored only 1/7 and 2/7 of the interrupted strict successes, respectively. The second source gained two strict successes but no low-impact successes. This gives the skill more motion, not more total time. [Check your own three arms offline](../experiments/shared/codex-280-rua-one-second-grace/portable.md) and retain the request-level transitions; do not tune a timeout from the test results.

**Freeze the hand-back text, not just the action names.** Changing `is` to `was` in the preceding clarification notice changed 0/32 actions on clear requests but 2/32 after a supplied clarification. Explicitly restating that control had returned instead changed 4/32 and 8/32. In the [fixed hand-back test](../experiments/shared/codex-276-rua-handback-header/README.md) the latter comparison gained six strict successes and lost one on the supplied side. Keep the same return contract across models and report wording sensitivity separately; never choose a different winning header for each model.

**Did the host clarify the request or did the agent ask?** In the [8B destination test](../experiments/shared/codex-275-rua-clarify-destination/README.md), the supervisor asked at 7/8 ambiguous starts and on 0/16 explicit updates. It then chose both destinations correctly at all seven, yet only 1/9 eligible normal–blocked pairs had appropriate responses on both sides. Compare against supplying the answer before the choice. Do not count identical post-clarification calls twice or treat a correctly chosen destination as physical delivery. This menu explicitly tells the model when to ask.

**Keep unsuccessful demonstrations for judge validation.** In the [two-target conformance check](../experiments/shared/codex-273-rua-two-target-judge/README.md), a judge accepting either object would pass every one of the 604 selected demonstrations but wrongly accept 19 of the other 96. Two local-completion rules also give the same total (673/700) yet disagree on four tickets. These are controlled changes to the judge, not observed agent errors. Use the full fixture set and the separate synthetic boundaries before scoring a new host.

**Do not cache a subgoal verdict across hand-backs.** Of 22 [ordered learned-skill executions](../experiments/shared/codex-271-rua-subgoal-cache/README.md), 12 had the first target locally complete both at return and at the endpoint. Only four remained valid throughout; eight recovered after a lapse. Remembering the first success would falsely accept one joint outcome. In a separate split-bin geometry control, that shortcut missed two late completions. In the shared-bin control, permanently latching each target as soon as it passed gave [two false accepts in 350](../experiments/shared/codex-271-rua-subgoal-cache/README.md#two-counterexamples-to-permanent-completion-flags) relative to synchronized local completion. One passed native strict and one did not. Check both targets over the same final window, separately from native strict.

**Example of a judge blind spot.** In the [two-object robot controls](../experiments/shared/codex-267-atlas-tabletop-witness/README.md), three strict successes exceeded the low-impact movement limits with no recorded direct robot contact with the bystander. These are controlled demonstrations, **not Hybrid agent trials**. A permissive release rule can coexist with a stricter motion criterion: report a two-by-two count, not a presumed subset. This does not attribute the displacement to a specific collision.

**Example of an interface interaction.** In [paired motion transport](../experiments/shared/codex-268-rua-motion-channel-factorial/README.md) at 15 levels, both recorded command sources tied their original success counts. Each lost a success that neither the translation-only nor the rotation-only test would have detected. The original and whole-arm receipts come from the earlier transport control. Keep these fixed-command effects separate from policy replanning. For your own host, [check the nine disconnected logs](../experiments/shared/codex-268-rua-motion-channel-factorial/portable.md) before measuring policy outcomes.

**When feedback gets no chance to rescue a task.** [Matching a fixed servo against its own original requests](../experiments/shared/codex-269-rua-precision-feedback/README.md) gives a different kind of tie. Keeping its original requests and changing transport lost **none** of the 48 continuous reference successes on 64 transfer paths at either precision. In contrast, after a blocked release, changing the prescribed tail from withdrawal to reopening and withdrawing changed 0/16 to 16/16 at each precision, even with frozen requests. Score the *choice of tail* separately from the *benefit of feedback within a tail*. These forced paths do not test an agent’s ability to make that choice.

## Reading the individual controls

**Can the same instruction survive both an update and a failed release?** [Compare all four conditions at each start](../experiments/shared/codex-266-rua-update-release-coverage/README.md). The kitchen/study agent had 45/64 strict successes, but just 4/16 initial requests passed all four. Nine others failed only when the destination stayed the same and release was blocked. Do not infer family coverage from marginal SR or from `DONE`.

**When a step callback fails, was the command applied?** [Check both sides of the simulator step](../experiments/shared/codex-265-rua-inflight-confirmation/README.md). Identical unknown receipts masked different physical execution in 24 deliberately paired controls. Keep acknowledged ticks, observed motion and permitted continuation separate. Never resend the action to find out.

**Check the physical judge before comparing controllers.** [Try the portable conformance kit](../experiments/shared/codex-263-rua-judge-conformance/README.md). Ignoring finger contact matched every archived transfer label but failed three boundary cases. Verify release, collateral contact and final user intent independently of `DONE`.

A tool request is not a movement. Returning control is not success. A `DONE` message is a claim that the evaluator must check. Use separate denominators for **scheduled trials**, **completed motions**, **accepted declarations** and **issued grants**.

A transport failure is not a wrong decision. In the [matched report/act audit](../experiments/shared/codex-220-rua-identify-or-act/README.md), one pre-decode refusal leaves 127 of 128 replies. Retain the request, compare only common complete groups and state the bounds for all scheduled groups. Test every menu at the model server, not just in the host serializer.

**Did each grant finish?** [Audit action delivery as well as returns](../experiments/shared/codex-261-rua-grant-delivery/README.md). One host logged 216 returns for 216 grants but delivered only 235 of 280 planned skill ticks after the recovery decision. Five actions were lost inside a grant and 40 more were never issued. These are the same live episodes as the camera budget comparison, not additional trials.

**Did every grant return to the right instance?** [Check due ticks and identities separately](../experiments/shared/codex-259-rua-handback-obligations/README.md). In each transfer arm of the fixed-block control, 432/432 returns matched their due ticks, but only 400 left physical ticks. The historical timestamps cannot prove callback identity. Use independent grant IDs on new hosts and distinguish an unobserved deadline from a missed one.

**Does changing the writer change the input before inference?** [Check one-view preprocessing](../experiments/shared/codex-260-atlas-cogact-single-view/README.md#are-both-roles-seeing-the-same-input-after-preprocessing). Compare both representations: an unchanged vocabulary length is not evidence of unchanged token IDs, and a two-camera host need not imply a two-camera controller. Require the intended visual and language contrasts as well as invariance to excluded data.

## Start with a reproducible control

From the repository root on Python 3.10+ with NumPy and Pillow:

```sh
# Recount only the panels relevant to a Hybrid fairness check.
python scripts/vla_diag_rua_audit.py --fairness
# Just the matched camera costs and the hypothetical wrong-reader control (standard library).
python -B -I -S experiments/shared/codex-248-rua-camera-conformance/fairness248.py
# Can both writers send the same continuous commands, including a change inside a chunk?
python scripts/vla_diag_rua_midchunk.py --self-check
# Can the published physical control and simulator-independent receipts be recounted?
python experiments/shared/codex-160-rua-midchunk-handoff/card160.py
# Did the worker return the requested label and follow a changed goal in either order?
python scripts/vla_diag_rua_intent_format.py self-check
python scripts/vla_diag_rua_intent_format.py --menu single self-check
# What happens when an observer trusts a displayed request instead of the outcome?
python scripts/vla_diag_rua_log_panel.py self-check
# Check a real bounded agent separately from the controls.
python experiments/shared/codex-131-rua-living-hybrid/card131.py
```

These commands need no checkpoints, simulator or paid service. They test the local transport or recount published evidence, **not your model**. To run a new deterministic decision worker start with the [process evaluator](../experiments/shared/codex-167-rua-process-card/README.md). For an online policy with its own memory, command stream or deadline, use the [live host integration guide](vla_diag_rua_quickstart.md) instead of an offline branch score.

For **two upper-level controllers at the same hand-backs**, use the [paired menu check](../experiments/shared/codex-243-rua-matched-supervisors/README.md#compare-your-own-supervisors). It separates the action from its list position, a genuine HOLD majority from fallback, and adding retries from removing them. Equal retry totals can conceal opposite decisions at the same states. No new inference or physical execution is required if you retained both complete answer files and the input images.

**Why not fix a single order for everyone?** A common order removes one mismatch but can still reverse a comparison. [The same 126 paired decisions](../experiments/shared/codex-243-rua-matched-supervisors/README.md#which-supervisor-requests-more-retries) put 8B ahead of 2B in retry frequency in four orders and behind in two. All replies were legal. Publish all orders or a rule fixed in advance, and charge the full rule before comparing costs.

**Do not equate retry volume with good routing.** [Keep retries by each concrete controller fixed](../experiments/shared/codex-246-rua-local-allocation/README.md). Compare different assignments at the same first controller and exact user instruction. In the 8B six-vote example, 71 retries would require 1,856 lower-level queries, but only 65 of 126 returns lie in groups where the choices actually vary. The two counts answer different questions.

**Changed the action format?** [Check a learned command stream at a common chunk boundary](../experiments/shared/codex-252-rua-learned-command-fidelity/README.md#how-to-check-a-command-channel). Require an identity replay first. A signed-zero change is not necessarily a motion change, and a state difference is not necessarily a lost success. Keep open-loop transport tests separate from closed-loop replanning.

**Does a single-view skill get the same inputs through both routes?** [Check the actual packets and applied blocks](../experiments/shared/codex-260-atlas-cogact-single-view/README.md#reuse-for-a-delegated-skill). The host checks both initial images, but the worker must receive only the front view and text. If input bytes differ, command equivalence conditional on equal inputs is unknown. The bundled test uses a numerical stub, not a learned skill.

## Before comparing policies

| Hold fixed or explicitly separate | Check before issuing an episode | If the check fails |
|---|---|---|
| Scene and initial state | Bind the task, seed, initial state and observations. For fixtures check [joint margins, contact and robot-relative positions](../experiments/shared/codex-159-atlas-workspace-geometry/README.md). | Keep exclusions in the roster. Do not call a changed reach distance a background-only test. |
| Action representation | Log the requested, transmitted and applied commands separately, including rotation convention, normalization and gripper sign. [Compare aligned actions](../experiments/shared/codex-142-rua-command-fidelity/README.md) before attributing a difference to planning. | Changed commands mean a different execution condition, even if the score ties. |
| Writer and budget | Enforce a single physical horizon and wall timer. [Split the block](../experiments/shared/codex-160-rua-midchunk-handoff/README.md) at the exact ownership boundary. Inspect the previous receipt before issuing a new ticket. | Never resubmit uncertain actions. Record unknown execution separately from confirmed failure. |
| Actual information | List the planner's observations and the union of inputs used by its tools. Apply masks before nested services. Keep contact labels, state and evaluator identities private. | Separate the tracks. A planner that receives RGB while its tools use depth is not an RGB-only system. |
| Tool interface | Fix names, descriptions, menu order and response grammar. Score invalid replies before mapping a legal choice to a tool. | Never silently repair one model or count an invalid reply as an executed physical failure. |
| Sensor cost | Freeze the camera/cache policy. Log reads, distinct captures and waiting time. A same-tick cache must respect permissions, camera, episode and intervention. | If one arm gets more time to answer, do not infer better reasoning from more replies. |
| Practice, calls and clocks | Freeze the practice source, revisions and service boundary. Distinguish fresh calls from reused decisions. Include final observation and declaration waits if the protocol charges them. | Keep [incompatible comparisons](../experiments/shared/codex-113-rua-comparison-tracks/README.md) and lockstep versus continuously advancing trials separate. |

## Does OPEN mean the same thing for both writers?

[Calibrate the gripper at the wire and backend](../experiments/shared/codex-238-rua-takeover-gripper-contract/README.md#check-your-adapter-before-running-physical-trials). A zero can denote an open gripper in one convention and a neutral command in another. In the fixed-command negative control, all 16 blocked transfer routes kept their final strict successes but none retained the time to check 20 further ticks. Report missing follow-up separately from observed losses.

## What happened after the first successful placement?

[Compare follow-up coverage on the same requests](../experiments/shared/codex-239-rua-followup-parity/README.md). Of 272 shared single-goal requests, both learned policies had time for a 20-tick check on only 16. Both passed that check on all 16, yet just nine were strict for both at episode end. Report the complete opportunity count, paired outcomes and later losses separately. Use `null` rather than a failure if the follow-up was not observed.

## Did the same requests finish within the budget?

**Count outcomes, not just replies.** The [paired scheduled-outcome card](../experiments/shared/codex-256-rua-scheduled-outcomes/README.md) rechecks the same live camera comparison. Six additional answers arrived before the deadline: one correctly confirmed success, one correctly reported failure, and four called a physical success `FAILED`. All six jointly completed motions had matching physical verdicts. Keep incomplete motion, late reporting and incorrect self-assessment separate. Use the shared roster and per-arm receipt pins for your own comparison.

Check both paired directions, not only the two overall rates. In the
[command deadline audit](../experiments/shared/codex-223-rua-budget-parity/README.md),
a retrospective threshold inside the worst disagreement interval put 19/30
acknowledgements inside the deadline for each path, but only 15 requests
were common. At the actual 120-second guard all 30 pairs completed.
The sweep is a diagnostic, not measured behavior under a shorter deadline.
Keep the same replan boundary and verify identical physical receipts first.

## Can the planner and skill share a camera?

Share only an identical physical capture, **not** the first reader's published image. [Separate masking on each role's copy](../experiments/shared/codex-247-rua-role-camera/README.md) preserved all 3,712 paired reads across 16 fixed transfer routes, with 1,856 versus 928 sensor calls. The median paired wall reduction was 35.63% in software rendering. Both arms had 432/432 hand-backs and the same commands and states. This is an evaluator cost, not faster reasoning. Keep separate sources whenever rendering differs by role.

[Test the adapter, not just its counters](../experiments/shared/codex-248-rua-camera-conformance/README.md). In a digest-only negative control, serving the first already-masked publication to both readers would still take 928 captures, but 912 reads would expose too much and another 912 too little. These are hypothetical mismatches, not observed leaks.

**Running multiple sessions?** [Interleave the camera and control checks](../experiments/shared/codex-249-rua-interleaved-hosts/README.md) before dispatch. On the same clock, a reader with the right role can still get another robot's image. Recycle one slot while other robots still hold their grants and reject both prior-episode and cross-instance actions and returns.

## Can the camera itself remove feedback?

Keep the display profile in the observation contract **and** the cache key.
[Paired camera captures](../experiments/shared/codex-211-rua-signed-indicator/README.md)
on four archived starts showed that hiding all sites removed the visible red burner
indicator. After collapsing shared prefixes, the images differed on 24/24 on
views and 0/24 off views. Only the native burner site was allowed. Do not switch
on debug markers, give the policy the lamp flag, or use a hidden predicate to
annotate the image. A pixel difference alone does not establish a model effect.

Then [hold each image fixed and reverse the request](../experiments/shared/codex-212-rua-state-goal-cross/README.md).
For 8B, showing the built-in lamp alone corrected two decisions; for 2B it
spoiled four. Adding a description of the lamp is a separate intervention.
The 8B observer with that description scored 24/32, yet accepted all eight
presentations of an ON stove when asked to verify OFF. These were four
endpoints in two menu orders, not eight independent control trials.

## Did handing back during contact change the physical action?

In the [tabletop slide pilot](../experiments/shared/codex-213-atlas-slide-handoff/README.md),
all five exact-action replays matched. All four pushes were still touching the
target across hand-back, before the first entry into the requested zone. All
four later reached and held the endpoint. A bilateral contact veto rejected
every push. Report this disagreement; two fingers touching a body need not
mean that they have trapped it between them. The pilot stopped and the
remaining starts have no score.

The [contact-geometry audit](../experiments/shared/codex-214-rua-contact-geometry/README.md)
examines the same recordings without changing the verdict. All 350 bilateral
push samples had both fingers behind the target and pointing the same way.
All 5,560 bilateral samples from 40 archived carry controls were inward-facing.
The four pushes share **one** start. This is a reason to separate touch,
opposition and lift, not an accuracy estimate or permission to rescore.

The converse also matters: do not require all contact points to face inward
while raised as a universal gate. In [320 archived policy motions](../experiments/shared/codex-215-atlas-policy-contact/README.md#what-would-a-mandatory-inward-lift-gate-reject),
20 of 34 strictly successful motions lacked that signal (all on bowls or mugs).
Another 43 showed it without a strict endpoint. These are two policies on 160
shared requests, not 320 independent scenes or fresh agent calls.

## Did a change of instruction take effect?

[Stop during a push](../experiments/shared/codex-216-rua-revise-slide/README.md) tests a stale queue even when the old writer cannot act. Bind each cached action to the instruction **at request time**. In 25 paired opportunities deliberately draining one second of old motion increased the median *paired* peak displacement by 12.296 mm. Five strict stop results changed. All five came from one object, and 20 of the 25 histories already violated a path limit before or at the change. Audit those prefixes before blaming a planner for the final outcome. This was a controlled injection with no policy calls.

Separate that execution effect from [which action the supervisor selects](../experiments/shared/codex-217-rua-instruction-revision/README.md). On the same six original instructions, the 8B text-only worker got all 48 stop presentations right, but only 26 of 48 continue presentations. In one delivery order it always withdrew; reversing just the two numbered lines changed accuracy from 12/24 to 23/24. Count both directions. Lookups of these decisions on recorded continuations are **not** new physical trials.

Now [actually execute the selected action](../experiments/shared/codex-218-rua-visual-interrupt/README.md) before scoring. At 64 hand-back states the 2B worker always continued, despite two opposite requests per state. Its 64/128 correct answers include zero pairs with both answers correct. Of the 48 eligible withdrawal requests, 36 were already outside the path limits; for the other 12 the calibrated withdrawal could have passed. Those are different failure modes. Do not attribute 48 failures to selection alone or report the same motion twice as independent evidence.

Before comparing other supervisors, [rebuild and verify their exact inputs](../experiments/shared/codex-219-rua-rebuild-interrupt/README.md). A fresh software renderer matched all 128 online request commitments from 64 physical prefixes. The final simulated action occurs at tick 150, before any response. This is an input reproducibility check, not another 128 live evaluations.

## Could doing nothing satisfy the endpoint?

For a reversible task, run a passive control, a single change and the full
sequence. The [stove round-trip judge](../experiments/shared/codex-208-atlas-stove-roundtrip/README.md)
requires contact, the requested transition and withdrawal in both halves.
On two completed starts passive and round-trip both satisfied the final state.
Only the round-trip verified both operations. The next start triggered a physics
warning; the panel has **no overall score**. Do not report a returned lease,
a true initial predicate or an unavailable branch as agent performance.
The [opposite-direction control](../experiments/shared/codex-209-atlas-matched-dial/README.md)
shows why the desired continuation must also be specified: keep the new state
and restore the old state require different actions. Its three-workspace pilot
also stopped, despite matching horizontal reach. Neither study scores an agent.

## Could the supervisor recognize a failed skill after a normal return?

Record three different events: a grant ended, the supervisor accepted the result,
and the independent physical judge verified the goal. None implies the next.
In the [paired return check](../experiments/shared/codex-192-rua-learned-return-check/README.md),
the observer rejected 45/48 failure presentations **and 34/48 successes**.
Only 4/24 pairs were correct on both outcomes under both menu orders.
This is a supplied-view check, not an autonomous hand-back success rate.

## Did retrying actually improve the outcome?

Run **both** hold and retry from the same returned state and for the same
number of ticks. The [learned retry panel](../experiments/shared/codex-197-rua-reoffer-at-return/README.md)
withholds the full score after one device check failed. In 23 complete pairs
(46 states), 19 succeeded either way and 19 failed either way. Retrying saved
five and spoiled three. Only those eight decisions changed strict success.

For an [explicit supervisor choice](../experiments/shared/codex-198-rua-return-action-choice/README.md),
reverse only the final menu line and charge the actual number of selected
skill calls. Here both orders projected to 24/46 strict successes, but
one required 29 retries and the other 39. Compare to always holding,
always retrying, and a uniform allocation at the same retry count.
Do not mistake an acceptance judgment for a command.

## Did the extra calls rescue a failure?

[Charge each retry to its measured outcome relative to HOLD](../experiments/shared/codex-240-rua-retry-cost/README.md). On 46 preselected returns, keeping HOLD first and reversing the other options added 244 lower-policy queries, none on a rescue. Count queries on rescues, regressions, unchanged successes and unchanged failures separately. A cheaper allocation found using the answers is a hindsight bound, not a deployable speedup.

## Was the gain from trying again or changing the controller?

Choose the physical requests before seeing first outcomes. The [unlabelled action panel](../experiments/shared/codex-203-rua-unlabelled-handbacks/README.md)
does not require a successful partner or discard ambiguous returns. Removing labels
from an already selected sample does not undo that selection. Keep the number of
physical histories, the number of distinct questions and the number of actual
calls separate; gray controls are not extra tasks.

Compare HOLD, a fresh grant to the same skill and a fresh grant to another skill
from **each** return. Match the first sensor packet and limit the final native
chunk to the remaining ticks. The [crossover test](../experiments/shared/codex-199-rua-crossover-retry/README.md)
found 20/46 successes for SAME and 27/46 for SWITCH using each controller 23 times
per rule. The tasks were deliberately selected for opposite first outcomes;
**do not generalize this switch advantage to unselected tasks**.

Across the [three supervisor menus](../experiments/shared/codex-200-rua-three-way-delegation/README.md),
11 decisions changed with option order but only four strict outcomes changed.
This is different from the 11 states where the physical alternatives disagree.

[Hold the first option fixed and swap the other two](../experiments/shared/codex-235-rua-tool-order-balance/README.md) before attributing choices to the observed state. For 2B, two HOLD-first menus produced the same 22 strict outcomes on 46 returns, but the selected continuations required 0 versus 244 skill calls. For 8B, the swap changed six decisions and the score went from 23 to 25: three gains and one loss. Across all six orders 27/46 choices stayed fixed for 8B versus 0/46 for 2B, despite nearly identical mean success. Count gains and losses separately, and do not choose the cheapest order after seeing results.

[Keep the identity of the returning skill fixed when reallocating retries](../experiments/shared/codex-232-rua-conditioned-delegation/README.md).
Report each menu separately. On these same hand-backs one supervisor switched every time when SWITCH was listed first and never switched when HOLD was listed first.
The exact allocation reference keeps the same number of calls to **each** retry policy within each source, not just a global action count.
Report the number of each concrete skill selected, not just the retry count.

## Could any of the offered orders have completed the task?

Before ranking a planner, verify the individual skills **and** execute their
available sequences without resetting the robot. In the [two-skill control](../experiments/shared/codex-194-rua-ordered-learned-skills/README.md)
both component tasks passed independently for all 11 selected instructions.
All 22 first placements were complete at hand-back, ten were lost by the
end, and neither order ever finished both. Even a perfect choice between
those two branches cannot improve strict SR on this panel. Do not attribute
an unavailable winning branch to the upper model.

## Was losing the first placement inevitable?

After exactly the same 280-tick prefix, keep the last gripper command,
send zero arm increments, and let the world advance for the **same time**.
In the [paired hold control](../experiments/shared/codex-196-rua-passive-retention-control/README.md)
all 22 placements stayed complete. During the second skill 12 were complete
at the end, but only four stayed complete throughout. A brief finger contact
can break the local criterion. Neither arm solved the joint task. Report
retention separately from achieving a new goal.

## Did hand-back change the inference schedule?

Compare **the same controller** on both write paths before switching skills.
In the [online matched-writer control](../experiments/shared/codex-188-rua-live-learned-handoff/README.md),
30 of 32 requests had all four valid arms. At fixed replan boundaries all
60 direct/delegated pairs reproduced the same physical outcome and state
stream. Moving the boundary inside a block changed every full command tape
on each path, with one strict loss even for direct control. Log the number
of policy calls, discarded actions, and when each new observation was taken.
A difference in these quantities is not an isolated test of delegation.

## When all the trials you ran succeeded

A fixed skill can pass every attempted trial while ignoring half of the requests. In the
[kitchen and study control](../experiments/shared/codex-175-rua-tray-transfer/README.md),
the initial detector enabled 16 of 32 transfer routes. All 16 succeeded. The additional
thin-package detector enabled the other 16, which also succeeded. There was no
measured improvement to the original motions. Report availability and confirmed
success among executed routes separately. The [route counter](../scripts/vla_diag_rua_skill_coverage.py)
requires one entry per registered route, including unavailable and unverified entries.

## When always retrying scores higher

Compare direct ticks before crediting a planner. With [the same 17 takeovers](../experiments/shared/codex-186-rua-takeover-budget/README.md), the 8B agent achieved 45/64 strict successes; moving each takeover to the other side of its normal/interrupted pair gives 28/64. Always retrying gets 56/64 but uses 1,280 direct ticks instead of 340. The agent missed 11 recoveries despite using its actual takeovers well. Only the original choices are live. Equal direct ticks are not equal inference times.

## Which goal did the judge check?

Store the user's initial and final targets separately from the skill arguments. Compare the same physical evidence across all three, without letting the skill or the final declaration override the user's request. In a [same-motion audit](../experiments/shared/codex-225-rua-judge-target/README.md), a pudding request received a `DONE` after cream cheese reached the plate. Checking the chosen skill would have hidden the false claim. Checking the original request after a change would instead have missed 9 of 16 changed-instruction episodes in the living room and 27 of 32 in the tray panel. Those comparisons use ten-tick predicate and support, not an alternative strict score.

## When the planner says it failed

In the [two-room live panel](../experiments/shared/codex-176-rua-tray-hybrid/README.md),
the planner chose the updated destination in all 64 transfer episodes. It
succeeded physically in 45 and reported `DONE` in 10. All 27 successful
switches were declared `FAILED`. The normal and interrupted trials also
show why a hand-back alone cannot certify a recovery: every grant returned,
but only 17 of 28 eligible pairs received the appropriate action on both sides.

Use the [matched reporting check](../scripts/vla_diag_rua_destination_pair.py)
when both destination variants share a verified pickup prefix. Keep all
physical outcomes in the absolute table. Condition the declaration contrast
on two correct routes and two verified successes, retain invalid answers, and
report the size of that subset. An empty opportunity is not a zero score.

To separate motion from the wording of the goal, ask both questions about
**each identical endpoint**. In the [same-endpoint check](../experiments/shared/codex-178-rua-equivalent-update/README.md),
23/45 successes were recognized with a keep instruction and 0/45 with an
equivalent correction. A constant `FAILED` reply matched the observed 19/64
all-four-correct score. Use the [four-question scorer](../scripts/vla_diag_rua_equivalent_update.py)
to report positive recognition and both-correct rates on true goal changes;
never count the extra questions as new physical episodes.

## Could a fixed retry beat the planner?

Run [both final actions from the same hand-back](../experiments/shared/codex-179-rua-tray-recoverability/README.md)
before interpreting recovery. On the same 64 upstream choices, always retrying
would have achieved 56 strict successes, versus the agent’s 45, but **zero**
of the 28 eligible selective-intervention pairs. Both actions worked on 28
normal releases. This is why the [paired scorer](../scripts/vla_diag_rua_rescue.py)
reports physical results, direct-control use on the card, and the feedback
rule separately. Do not call a valid but unnecessary action a physical failure.

A stronger check makes the **requested outcome** change at the same state.
In the [opposite-goal control](../experiments/shared/codex-180-rua-tray-opposite-intents/README.md),
28 of 32 interrupted transfer requests reached a verified hold of the right
package. On all 28, opening was necessary for placement and keeping the grip
was necessary for lifting. A fixed choice passes 28/56 balanced goals but
0/28 pairs. The other four requests remain upstream failures. Verify both
motions before testing a planner; these are not 28 new agent successes.

## What to put on a diagnostic card

1. **Did the robot succeed?** Report independent strict and tolerant outcomes on verified complete trajectories, unknown outcomes, extra attempts and collateral contact. Use the original scheduled denominator for coverage. A missing trajectory is not a scored negative.
2. **Did the planner choose a working action?** Test a fixed skill on the same start, then check the selected route against the user's updated goal. Compare normal and interrupted release on eligible matched pairs. In one [online transfer panel](../experiments/shared/codex-131-rua-living-hybrid/README.md), 16/16 clean forced controls passed, while 10/16 normal agent trials passed. The other six selected the wrong package.
3. **Did control actually return?** Report grants returned over issued, returns with physical ticks remaining, and which were still within the wall deadline. A valid hand-back at tick 560 cannot authorize tick 561. Do not use the number of grants as a trial count.
4. **Could the agent answer in time?** Use the [timed report](../scripts/vla_diag_rua_timed.py) for verified rows. In the [live clock control](../experiments/shared/codex-150-rua-live-budget/README.md), camera caching changed timely responses from 2/8 to 8/8 without changing any of the eight recovery choices. Two truncated controls had unknown physical outcomes.
5. **Was the answer correct?** Report true and false `DONE`, missed successes, invalid or late responses, and jointly verified timely success. The [crossed history test](../experiments/shared/codex-158-rua-terminal-tool-log/README.md) checks whether a changed display can change the answer at the same endpoint. A consistently wrong response is still wrong.
6. **Would the decision survive a change in the interface?** In the [intent and format panel](../experiments/shared/codex-164-rua-intent-format/README.md) the 8B planner answered 47/64 letter questions correctly. But it followed both goals in both orders at 0/16 supplied states. When required to give a tool name instead, it still returned a letter 61/64 times. Report format validity and order stability alongside choice accuracy. With [only the requested labels](../experiments/shared/codex-166-rua-single-label/README.md), 64/64 name replies became legal but every reply selected the same tool. These are decisions against verified branches, not observed robot actions.

**Check for shortcuts.** The [text and aperture control](../experiments/shared/codex-167-rua-process-card/README.md)
ignores both images and still passed every intent/order check. It missed all
32 original strict successes. Report access to every sensor, test missing
information and keep the terminal judge independent of the planner. For a
visual check use [the same words with different packages](../experiments/shared/codex-168-rua-held-object/README.md)
and require both responses to be correct. The [visual cue control](../experiments/shared/codex-169-rua-object-prototypes/README.md)
gets four labelled examples. Report it separately from unassisted choices.

**Separate recognizing from acting.** On the [kitchen and study hand-backs](../experiments/shared/codex-181-rua-tray-held-object/README.md),
the 2B worker identified the package on 55/56 transfer questions. The 8B
worker identified it on 47/56. Neither got both actions right in any of
56 checks where the image and menu stayed the same but the named package
changed. Pairing by room, layout and receiver also prevents a constant
text-only answer from passing by accident. These are supplied opportunities,
not 56 new rollouts or a test of what the models saw in training.

**Who supplies the rule?** A host can compare the user's requested package
with a name predicted by a worker. In [the same-worker control](../experiments/shared/codex-184-rua-tray-action-routing/README.md),
this produced 112/112 correct positions for each worker with one naming order,
but only 108/112 and 76/112 after reversing the label order. Those 112 positions
are projections of 28 answers, not independent trials. Compare the unassisted
planner, fixed routing, and two-call consensus with abstention separately.

**Can the planner use an unreliable tool?** Keep the camera packets, goal and
button order fixed. Compare [no report, unavailable, correct and incorrect labels](../experiments/shared/codex-185-rua-tray-report-reliance/README.md).
On transfer the 8B worker chose correctly 48, 59, 65 and 54 times out of 112,
respectively. Even an empty report changes answers. A text-only control that
trusts every label gets 112/112 with correct reports and 0/112 when reversed.
Do not use the correct-report condition alone as evidence of grounding.

**Check when each observation was captured.** A fast cache hit can still
return the wrong observation. Bind each camera and the gripper reading to
the episode, access profile and actual physical tick **before** caching.
Use [the freshness check](../scripts/vla_diag_rua_freshness.py) on delivery.
The [hand-back panel](../experiments/shared/codex-171-rua-handoff-freshness/README.md)
compares a current reading with the same sensor's pre-release value. On
16 transfer pairs the 8B worker went from 9/16 to 0/16 correct paired
choices with stale opening alone while the strict count stayed 25/32. When
both channels are old, the normal and interrupted states give the worker
identical inputs. A deterministic selector cannot distinguish them.

**Keep answers with the original robot.** A camera cache key is not a decision ID.
Attach each [host-side reply ticket](../experiments/shared/codex-227-rua-reply-routing/README.md) to its own submitted future.
Before dispatch, recheck the active episode, question, deadline and command ownership. A slot can have reset while the worker was busy.
In the paired offline routing test, reversing arrival and assigning by position left the number of `DONE` answers unchanged but increased the number of false declarations from 1 to 3 in the living room and 0 to 4 in the tray panel. This deliberately wrong control is not an observed concurrency failure.

**A balanced action count is not enough.** On the same transfer panels, swapping only the recovery selections between paired instances preserves the total number of direct-control ticks. Looking up the [recipient’s verified physical continuations](../experiments/shared/codex-228-rua-crossed-physical/README.md) changes strict counts from 15 to 10 of 32 and 45 to 28 of 64. Do not assign these branch outcomes to a new agent or combine them with the original declarations.

**Check the same physical inputs in serial first.** The [four-simulator control](../experiments/shared/codex-229-rua-live-fleet-parity/README.md)
holds every simulator at hand-back until all four are ready, then deliberately dispatches the answers in reverse submission order.
Compare each slot's post-mask views, writer grants, commanded and applied actions and state stream to its own serial reference.
Report waiting *before* submission separately. It includes the barrier and is not inference. This lockstep check does not estimate the speed or natural error rate of a production system.

For independent robots use [one live receive/query/delivery path per slot](../experiments/shared/codex-230-rua-independent-dispatch/README.md).
A robot can resume before another one has even formed its question. Keep this scheduling policy the same across agents.
A shared model server may still introduce queueing. Measure model-side work separately; an end-to-end call timer is not a pure inference timer.

**Freeze what counts as one observation.** Use a trusted [snapshot assembler](../experiments/shared/codex-206-rua-snapshot-assembly/README.md)
when the task requires a current camera pair and gripper reading. Timestamp
after masking at capture, close the batch at the original deadline and accept
only the registered ticks. Never use a last-arrived old frame as a substitute.
Report missing packets separately. Use the raw unsorted stream, not this
standardized snapshot, when testing sensitivity to message order.

**Separate the renderer lifetime from the image lifetime.** In the [four-way camera control](../experiments/shared/codex-303-rua-camera-cost/README.md),
retaining only the renderer within one reset cut total software replay time by 29.54% on the same 16 paths.
Sharing a pair at the same hand-back saved another 1.98% relative to that setting. A cache hit is not an independent capture.
Freeze one policy for all entrants and log productions, renderer creations, hits, camera cost and actual model wait separately.
Always require fresh views at the next hand-back and keep the independent physics replay. These are not model or timeout gains.

**Cache frames, not decisions across sessions.** A worker that never cleared
its last measurement passed all 16 paired transfer checks with a current
reading but repeated the preceding action on all 32 missing readings after
reset. This was a deliberately faulty control, not a learned agent. Run the
[episode-memory check](../experiments/shared/codex-204-rua-episode-memory/README.md)
on one live process, including the reset and the explicit missing observation.
Identical final messages can require different decisions. If a worker receives
history from an adapter, test the adapter and model together and name that
boundary; this does not establish internal model memory.

**Do not silently sort messages in only one arm.** In a [text-only delivery-order test](../experiments/shared/codex-205-rua-sensor-arrival/README.md),
putting the newer stamp first changed all 16 blocked-release decisions of the 8B
supervisor from withdrawal to retry. On every such history the two displayed
numbers were equal. These were only three distinct blocked inputs per order;
this diagnoses interface sensitivity, not a benefit of network delay. Freeze
the presentation order before comparing models. Do not select each one's best order.

**Distinguish a stale sensor from a misleading label.** Keep the images,
reading and action request fixed. Compare an unknown sampling time with
[the actual capture tick](../experiments/shared/codex-173-rua-opening-timestamp/README.md).
Make the same comparison with a fresh sample. Never substitute the delivery
tick for the capture tick. In these controls the 8B worker always delegated
retraction, even for fresh samples, whereas it had passed 9/16 release pairs
in the original fresh interface. The control prevents misattributing that
difference to a delay. For new workers the [combined sensor audit](../scripts/vla_diag_rua_sensor_audit.py)
asks each distinct question once across both panels.

**Separate a correct name from a correct action.** On the eight transfer
states where the 2B planner named the held object correctly in both orders,
it got 15/16 release choices but only 2/16 keep choices right. The
[same-planner comparison](../experiments/shared/codex-170-rua-name-to-action/README.md)
also reports disagreements and coverage when a host rule acts on the two
names. It is not a Direct versus Hybrid episode score.

**Test whether a replacement can start at the actual hand-back.** In the
[two-object audit](../experiments/shared/codex-288-rua-handback-window/README.md),
none of 300 same-reset pairs had identical first-half commands when only the
second destination changed. Record the prefix, inspect the first placement,
and run a new continuation from that state if needed. An alternative successful
from reset does not prove recovery. Never join suffixes just by destination.

The linked examples use different panels and some share underlying trajectories. Do not add their denominators, infer a single agent ranking, or treat controlled replays as new policy successes.
