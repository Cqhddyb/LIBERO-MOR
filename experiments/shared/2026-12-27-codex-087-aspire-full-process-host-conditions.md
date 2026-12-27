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
