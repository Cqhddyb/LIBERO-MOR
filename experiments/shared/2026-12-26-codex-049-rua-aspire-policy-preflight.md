# Codex 049 · RoboRSIBench ASPIRE policy preflight and接入审查

## 2026-12-26 | 计划

- 以用户提供的 RoboRSIBench ASPIRE 官方接入文档为准，复核 ASPIRE 是否适合作为 VLA-Diag 的 RUA 前端。
- 不改写三方冻结的 `EXPERIMENT_PLAN.md`，不读取或触碰 `libero_object` 任务 7--9，不启动第三方 GPU 服务，不产生物理分数。
- 在已有 Codex 047 admission contract 和 Codex 044 live-host core 之上，增加一个可执行的、fail-closed 的 policy-tree provenance gate，避免真实 IPC 前把错误版本、错误端口或错误策略目录带入评测。
- 通过单元测试验证：版本钉死、入口结构、服务端口、receipt 哈希和零分边界。

## 2026-12-26 | 官方文档复核结论

**可以利用，而且应作为 RUA 的首选成熟前端；不能直接把 RoboRSIBench 的官方分数当作 VLA-Diag 分数。**

文档提供了我们此前自定义 RUA 桥接缺失的四个关键层：

1. `Policy(BasePolicy)` / `run_policy(...)` 作为正式 Worker 入口，支持 Unix socket path 或已连接 socket，并提供独立 receipt connection。
2. `api.read` 的授权读取、同帧观测引用和过期语义，适合映射到 VLA-Diag host-owned observation gate。
3. `api.robot.plan_*` 与 `api.action` 分离，适合分别记录规划证据、动作请求、准入步数、实际执行步数、预算和执行后观测。
4. Playground → skill freeze → Exam 生命周期，以及 `api.model.open` / `api.model.coding` / `api.model.request.attempt` 的用量和重试计量，适合评测 RUA 的技能构建、迁移、反馈响应和 real-clock/inference-wait。

RoboRSIBench/ASPIRE 仍然不能拥有 VLA-Diag 的最终判分权：`api.done()`、ASPIRE `report.json` 或官方成功率都只是 agent declaration / 外部证据。正式成功必须保持：

```text
agent_declared_done AND independent_vla_diag_check_passed
```

最终仍由 VLA-Diag 生成 strict、strict20、relaxed、weak、旁物接触、terminal hold、recovery 以及 CPU/no-render replay；官方 RoboRSIBench score 不进入 native VLA leaderboard。

## 本步实现

新增目录：

```text
experiments/shared/codex-049-rua-aspire-policy-preflight/
```

包含：

- `aspire_policy_preflight.py`：不 import / execute 第三方策略的静态预检器；
- `contract.json`：机器可读接入边界；
- `test_aspire_policy_preflight.py`：4 个 fail-closed 单元测试；
- `README.md`：运行方式和证据边界。

预检器要求：

- `policy.py` 存在且静态声明 `class Policy(BasePolicy)`；
- `upstream/` 精确钉到 `fa00f0ef2bc1d91d594b9aa502c22133c9f538f7`；
- `aspire_runtime/`、`prompts/`、`ports.json` 存在；
- `sam3` 和 `contact_graspnet` 端口有效且不同；
- 对策略/config 文件生成确定性 manifest 和 receipt SHA-256；
- 明确记录 `physical_trials = 0`、`model_scores = 0`、`sealed_holdout_touched = false`；
- 任何版本、入口或端口错误都返回 `rejected`，不能降级成可运行结果。

## 验证结果

```text
Codex 049 preflight tests: 4/4 OK
Codex 047 ASPIRE admission tests: 7/7 OK
Codex 044 live-host tests: 6/6 OK
```

本步没有：

- 导入真实 `RoboRSIBench/policy/aspire/policy.py`；
- 启动 SAM3 或 Contact-GraspNet；
- 建立真实 Worker↔VLA-Diag socket IPC；
- 运行非封存任务 Playground/Exam；
- 产生 RUA 物理轨迹或模型分数。

因此本步是 **接入层 preflight 完成**，不是“真实 ASPIRE RUA 评测已完成”。

## 下一步闸门

1. 获取并核验 RoboRSIBench 的真实 `policy/aspire` 目录，先运行 Codex 049 preflight；
2. 在非封存任务上启动真实 `run_policy` Worker，接入 Codex 044 host；
3. 手动记录 SAM3 / Contact-GraspNet health receipt；
4. 做 1 个 Playground + 1 个冻结 Exam seed，保存 Worker IPC、`model-usage.json`、`plan.json`、skill freeze manifest 和服务快照；
5. 通过 VLA-Diag independent Check 后，才产生 strict/strict20/relaxed/weak 和 full-process Diagnostic Card。

只有第 5 步通过，才可以把 ASPIRE 记为真实 RUA 结果；在此之前只能记为 admitted / preflight / IPC smoke。
