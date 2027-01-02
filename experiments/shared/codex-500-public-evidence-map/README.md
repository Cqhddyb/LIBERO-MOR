# Which evaluation should I use? / 如何选择评测结果

**Choose the unit first.** A native policy solves a complete episode. A tool agent may call a bounded pose tool, or make one decision while a fixed skill handles most of the motion. A test of camera or actuator plumbing is not a policy run. Never add these denominators together.

**先选评测单位。** 原生策略用同一套 Core 和 Pace。工具代理按权限和任务单列。上层只负责一次接管时，需要同时报告本来可以救回几次、误伤了几次。相机、缓冲和交还自检只鉴别评测端行为，不能成为策略分数。

## 1. Native policies: ten on the common protocol

[Start a new policy](../../../docs/vla_diag_quickstart.md) · [Capability table](../codex-024-b3/ten_policy/table1_multidim_capabilities.md) · [20 Hz table](../codex-024-b3/ten_policy/table2_stage7_pace_closed_loop.md) · [Ten cards](../codex-079-multimodel-ten-policy-canonical-release/release/) · [Probe-specific changes](../codex-342-pace-displacement/README.md)

The table below is a compact view of existing measurements, not a new leaderboard. The middle columns count **different source tasks**, not attempts within an episode. Each source task has five distinct clean starts. Lockstep and Pace use exactly the same 39 conditions, not the 100 clean starts. “Lost / gained” counts the paired changes in each direction, not the difference of two percentages.

| Native policy | Clean /100 | Tasks with any success /20 | Tasks passing all five /20 | Lockstep /39 | Pace /39 | Lost / gained |
|---|---:|---:|---:|---:|---:|---:|
| OpenVLA-OFT | 33 | 13 | 3 | 9 | 16 | 0 / 7 |
| pi0.5 | 76 | 20 | 7 | 29 | 28 | 7 / 6 |
| UniVLA | 54 | 15 | 7 | 14 | 1 | 14 / 1 |
| GR00T-N1.7-LIBERO | 63 | 17 | 6 | 17 | 14 | 5 / 2 |
| CogACT-Libero | 81 | 19 | 12 | 23 | 21 | 3 / 1 |
| pi0-fast | 79 | 19 | 13 | 29 | 10 | 20 / 1 |
| SmolVLA | 53 | 16 | 5 | 10 | 14 | 1 / 5 |
| INTACT-zero | 68 | 18 | 7 | 20 | 20 | 0 / 0 |
| TBD-VLA | 71 | 20 | 7 | 26 | 20 | 11 / 5 |
| MolmoAct2-LIBERO | 85 | 20 | 13 | 32 | 6 | 26 / 0 |

- **Similar scores, different coverage.** UniVLA and SmolVLA differ by one clean success. SmolVLA covers one more source task at least once, but UniVLA passes all five starts on two more tasks. The [instruction-change check](../codex-486-core-request-transfer/README.md) asks a different question: was it the *same start* that succeeded on both requests?
- **Different clocks, different conclusions.** TBD-VLA and MolmoAct2-LIBERO switch order on the paired panel. This comparison includes the recorded controller configuration, hardware and action schedule. It is neither a universal speed ranking nor a real-robot result. The first eight runs did not independently verify that rendering and inference ran on the same physical GPU.
- **Evidence boundary.** The 560-slot Core excludes non-consuming inputs (`NC`); there are 5,255 applicable results and 345 `NC` slots across the ten policies. The archived CPU terminal-state replay counts cover these 5,255. Pace has four tracks per policy, 1,560 outcomes. The two added policies have exact CPU replay receipts for another 312 Pace episodes. The [original audit](../codex-024-b3/README.md) does **not** establish that for the 1,248 historical Pace outcomes. Recounting a public ledger does not resimulate trajectories. The strict success rate here requires the final ten ticks, not `strict20`.

## 2. RUA: what did the agent actually control?

[Choose a policy interface](../../../docs/vla_diag_rua_start.md) · [Test a tool-only agent](../../../docs/vla_diag_rua_quickstart.md) · [Controlled comparisons](../../../docs/vla_diag_rua_fairness.md)

| Question | Evidence and unit | Do not infer |
|---|---|---|
| Can a vision-language agent operate a bounded pose tool? | [Qwen3-VL-2B](../codex-024-rua/README.md): 0/39 Lockstep and 0/39 Pace; two tracks only. | No decline at zero is not cadence robustness. There is no eleventh Core policy. |
| Can a supervisor recover an interrupted push? | [8B in-loop takeover](../codex-413-rua-live-takeover/README.md): 16/16 normal, 15/16 interrupted. One real decision per episode; 15/15 measured rescue opportunities. All 288 delegations returned; only 32 were followed by direct control. | This is not open-ended planning or a four-track Pace result. |
| Does the answer depend on how the question is phrased? | [Two supervisors on fixed carry branches](../codex-485-rua-carry-supervisors/README.md): 16/32 under either wording, but opposite actions. | The model calls are real. The mapping onto already executed branches is offline. |
| Does service contention look like slow inference? | [Three receiver clocks](../codex-497-rua-service-contention/README.md): a full service pool accounted for 9 holds in the shared-slot control. | Controlled contention, not model quality or a long-duration stability test. |
| Can an on-time acknowledgment hide a canceled action? | [Drawer revocation](../codex-499-rua-drawer-revocation/README.md): for 8→4 cm, waiting 20 ticks passed 6/6; executing the old buffer for the same time passed 0/6. | Deliberately injected stale writes, not a measured bug rate. In the reverse direction even immediate takeover failed. |

## 3. What interventions establish

[Stage 8](../vla-diag-stage8-13arm-audit/table3_stage8_13arm_full.md) and [Stage 8B](../stage8b-prefix-complete/README.md) have separate dispositions. The original 13-arm audit found no joint pass. The later four prefix arms completed training and 740 clean evaluations. Each missed the necessary clean criterion. Only 896 of the 1,024 registered diagnostic slots were evaluated. The other 128 stay withheld; the formal gate is null, **not** four more formal negatives. No Stage 9 result is implied.

## 4. Reproduce from the repository root

The first command uses NumPy. The RUA example commands only need the Python standard library. These commands read public artifacts, not policies or private assets.

```sh
python -B -I experiments/shared/codex-500-public-evidence-map/check_map.py
python -B -I -S scripts/vla_diag_rua.py example live --text
python -B -I -S scripts/vla_diag_rua.py example carry-supervisors --text
python -B -I -S scripts/vla_diag_rua.py queue-audit --example 1 --text
python -B -I -S scripts/vla_diag_rua.py example revocation --text
```
