# Codex 048 · FastWAM safetensors compatibility

## 2026-12-26T12:34:00+08:00 | Codex | 步骤 01 | 计划

- **目的**：为 `codex-046` 的真实 FastWAM pilot 增加可审计的 HuggingFace/LeRobot `model.safetensors` 兼容层。上游 XPolicyLab loader 需要 `torch.save` payload；本 checkpoint 的 1,651 个键使用 `model.mot.*` 与 `model.proprio_encoder.*` 前缀。
- **不变项**：不修改 checkpoint bytes、RoboTwin 任务、`demo_clean` 配置、seed 100000、官方环境、官方 scorer 或 VLA-Diag 分母；不访问 `libero_object` 任务 7–9。
- **计划产物**：`fastwam_safetensors.py` 的 prefix-only converter、fail-closed contract tests 和远端 pilot receipt。
- **停止条件**：未知前缀、权重缺失/多余、动作维度不是 14 或 policy-server handshake 失败时停止，不改 checkpoint 以追求成功。

状态：`PLAN_REGISTERED; PHYSICAL_TRIALS=0`。
