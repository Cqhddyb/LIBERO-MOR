# Codex 046: RoboTwin FastWAM single-task policy-server pilot

## Status

`planned` · 2026-12-26 (UTC+8) · no policy episode started

## Purpose

Codex 045 established that the official RoboTwin `lift_pot` environment can
reset, expose observations, execute one finite qpos action, and close on an
allowed server. This step connects one released RoboTwin WAM checkpoint through
the official XPolicyLab policy-server protocol. It is a policy/runner pilot,
not yet a VLA-Diag benchmark result.

## Fixed setup

- benchmark: official RoboTwin 2.0;
- task: `lift_pot`;
- config: `demo_clean`;
- official RoboTwin revision:
  `11702113eb0ef07d57222e2de88770d020b925c5`;
- official XPolicyLab revision:
  `e17e8b0934d193374a1aa16d90c9f0c64ca46d2e`;
- policy: FastWAM released RoboTwin checkpoint, with checkpoint and dataset
  statistics hashed before launch;
- one policy-server process and one environment client episode;
- seed 0 / runner seed 100000;
- action type `qpos` unless the checkpoint contract rejects it;
- only an allowed server and an actually free GPU are eligible.

## Admission and evidence

The pilot may run only after:

1. checkpoint/config/action-dimension preflight passes;
2. policy server health and client handshake pass;
3. one bounded episode trace is saved;
4. official `eval_success` is recorded separately;
5. VLA-Diag independent checker and no-render/CPU replay are attempted;
6. the result explicitly remains outside the native VLA leaderboard unless all
   RoboTwin adapter gates pass.

A server with unrelated active processes must not be stopped or overcommitted.
The evaluator does not use the official task scorer as VLA-Diag strict success.
No `libero_object` task 7--9 is accessed.

## Stop conditions

Stop before an episode if the checkpoint cannot be loaded, the action contract
is ambiguous, the server is not healthy, or the selected GPU is not free. A
failed or zero-success pilot is retained as a negative/preflight result; do not
change the task, seed, config, checker, or denominator to obtain a positive
result.

## Expected artifacts

The public repository receives only a hashed manifest, command/config receipt,
and a concise result record. Checkpoints, videos, private paths and raw traces
remain outside Git.

`PLAN_REGISTERED; POLICY_TRIAL_PENDING; PHYSICAL_TRIALS=0`

## 2026-12-26T12:34:00+08:00 | Codex | 步骤 02 | 计划

- **同步与变更原因**：`codex-046` 计划的 FastWAM checkpoint 已复制到 H200-2 并通过源/目标 SHA-256 一致性核验，但实际加载发现 released checkpoint 是 HuggingFace/LeRobot `model.safetensors`，而 XPolicyLab FastWAM loader 当前只接受包含 `mot`/`proprio_encoder` 的 `torch.save` payload。不能把“文件存在”当作 adapter 通过。
- **目的**：增加一个只针对本 pilot 的、可审计的 safetensors→FastWAM state-dict compatibility shim；不改 checkpoint、不改任务/seed、不改官方环境或 checker。确认 1,651 个 checkpoint keys 能映射到 `mot` 1,649 keys 与 `proprio_encoder` 2 keys，`missing=0`、`unexpected=0` 后，再进入 official policy-server handshake。
- **设置**：checkpoint SHA-256 `4bde52ed3e7091e33459ce6b0a0e3c26a5c70332bc7b17fce6869a09e22cf8f6`；dataset stats SHA-256 `7a02c46cfc8c5e746c0afbe41fca73f723eda34cbc083f8ca54f76d8f7468095`；H200-2 GPU 1；RoboTwin `lift_pot`、`demo_clean`、runner seed `100000`；adapter 只在独立 pilot workspace 通过 `PYTHONPATH` shim 注入，不改 upstream checkout。
- **执行**：把 shim、key-prefix contract 和测试记录到本仓库；在远端用 `sitecustomize`/显式兼容层启动 FastWAM `Model`，先做真实权重加载，再启动一个 policy server 和一个 bounded environment client episode。官方 `eval_success`、VLA-Diag independent checker 和 replay 分开保存。
- **判据**：映射前缀只能是 `model.mot.` 与 `model.proprio_encoder.`；任一缺失/多余权重、动作维度不为 14、服务握手失败或环境资产不完整立即停止。兼容层通过不等于 policy success；在 independent checker/replay 通过前不进入 VLA-Diag leaderboard。
