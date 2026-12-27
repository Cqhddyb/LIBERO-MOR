# Codex 087 · ASPIRE 全过程宿主扰动能力扩展

## 2026-12-27 计划（UTC+8） | Codex | 步骤 01 | 计划

- **同步与冲突检查**：`v2-dev@99970e1` 已包含 Codex 086 的 RoboRSIBench/ASPIRE 文档门禁。当前 `EXPERIMENT_PLAN.md` 与封存任务 7–9 不改写；本实验只在 `experiments/shared/` 追加 RUA host-condition 能力，不改变既有 LIBERO 分母。未发现本地 `plugin/RoboRSIBench/policy/aspire` 私有 bundle；不会把 dry-run 或合成 fixture 写成真实 RUA 结果。
- **目的**：把用户要求的“全过程”扰动中可以由 ASPIRE 宿主 API 安全、可审计地注入的部分从 `contract-only` 推进到可执行 host proxy；同时明确哪些条件必须等待真实模拟器/世界 sidecar，防止把接口名字误当成实验完成。
- **范围**：对照 Codex 080 的 26 条条件与 Codex 083 当前实现，扩展并测试以下宿主边界：
  - observation：`vision_gaussian_noise`、`vision_brightness`、`vision_compression`；
  - language：`language_ambiguity`、`language_distractor`、`language_typo`（均要求显式、预注册的 `language_override`）；
  - proprioception：`proprio_joint_state_noise` 与显式 `proprio_missing` zero-fill 语义；
  - execution/action output：`execution_action_noise`、`execution_action_dropout`、`output_stale_action`。
  `vision_motion_blur`、`vision_defocus_blur`、相机外参扰动、`world_object_dynamics`、`world_distractor_object`、`world_environment_intervention` 和 `ood_unseen_object` 仍保持 blocked，除非有真实渲染/环境/曝光证据。
- **不改变的门禁**：条件标签继续对策略隐藏；每条非 clean 轨迹必须有 paired clean、condition receipt、trajectory、checker、manifest、replay；NC/not_run/invalid 不转 0；官方 `done()`/`report.json` 不成为 VLA-Diag score；真实跑前仍需 Codex 049、Codex 086、服务健康和独立 CPU/no-render replay。
- **实现设置**：复用 Codex 083 `AspireConditionProxy`，使用确定性 seed 派生的 NumPy 变换；变换前后都写入哈希事件，保留 depth/相机标定字段不变（除明确的视觉像素条件）；动作扰动只作用于可识别的动作数值载荷，未知对象 fail-closed；proprio 缺失条件采用显式 zero-fill + receipt，不声称物理传感器真的缺帧。
- **资源与输出**：本步骤无 GPU、无第三方服务、无物理 trial。输出目录为 `artifacts/rua/codex-087/`，代码目录为 `experiments/shared/codex-087-aspire-full-process-host-conditions/`。真实 ASPIRE pilot 仍等待私有 policy bundle。
- **判据**：新增条件的 validate/transform/receipt/hash 单元测试全通过；Codex 082 admission 只接纳已实现且有 host receipt 的新条件；blocked 条件仍明确拒绝；不得出现 `physical_trials > 0` 或 `official_score_imported = true`。

<!-- 执行前计划提交；结果追加在下方。 -->

## 2026-12-27 结果（UTC+8） | Codex | 步骤 01 | 完成

- **执行依据**：计划已在 `fe26c87` 推送；实现沿用 Codex 080/082/083 的现有协议，没有改写 `EXPERIMENT_PLAN.md`、冻结 LIBERO 分母或封存任务 7–9。
- **结果**：Codex 083 host proxy 现支持并测试 `vision_occlusion`、`vision_gaussian_noise`、`vision_brightness`、`vision_compression`、四类语言显式替换、`proprio_joint_state_noise`、显式 zero-fill `proprio_missing`、`execution_action_delay`、`execution_action_noise`、`execution_action_dropout` 和 `output_stale_action`。Codex 082 support matrix 已接纳这些 host conditions；模糊、相机外参、世界干预和 OOD 仍保持阻塞。
- **矩阵产物**：`artifacts/rua/codex-087/aspire_full_process_host_capability_matrix_v1.json`，包含 26 条 registry perturbations + 1 条 clean reference；`host_executable_unit_tested = 15`（含 clean）、`renderer_or_world_blocked = 12`、`bridge_registered_count = 15`、`host_executable_count = 15`。其中 `world_environment_intervention` 已从 ASPIRE bridge admission 移回 registered-but-not-yet-admitted，矩阵明确写成 `bridge_registered=false` / `host_executable=false`，不能作为可执行结果。
  `matrix_sha256 = 43805e8b671eaea5a38d56069149881a62d77fdf208b072f79c11b1e7de7792c`。
- **验证**：Codex 049/073/082/083/086/087 相关测试共 `44 passed`（加入真实 `RobotAction -> arms -> ArmCommand.target` smoke 与 stale-action receipt hook 测试后）；矩阵 `physical_trials = 0`、`official_score_imported = false`、`sealed_holdout_touched = false`。
- **解释**：这一步把 ASPIRE 的全过程条件从“只登记名称”推进到一组可复用、带哈希 receipt 的宿主变换；它还不是任何真实 RUA 模型成绩。真实 RUA 仍需要可访问的 `policy/aspire` bundle、外部服务健康、RoboRSIBench run、独立 checker 和 CPU/no-render replay。
- **下一步**：拿到 bundle 后优先跑 Transfer/Exam/supermarket/B1 的 seeds 0/1，先 clean + `vision_occlusion`，再按本矩阵逐步扩展到已实现 host conditions；不要直接跑仍标记 blocked 的 world/OOD 条件。


Schema note: `bridge_registered` means an explicit ASPIRE bridge entry exists; `host_executable` means the host transform and receipt path are unit-tested. Neither field is a physical-trial or score-admission claim.
