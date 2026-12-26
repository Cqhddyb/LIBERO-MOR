# Codex 047 · RoboRSIBench ASPIRE 接入审查与 RUA 评测适配

## 2026-12-26T11:32:18+08:00 | Codex | 步骤 01 | 计划

- **同步与冲突检查**：已同步 `origin/v2-dev@6b0d20b`。阅读 `EXPERIMENT_PLAN.md`、Codex 033/036/038/044 的 ASPIRE 适配记录；本步只新增审查记录和机器可读接口矩阵，不改写三方冻结总览，不读取 `libero_object` 任务 7--9，不占用被用户保留的 5090D-2/3/4/5、5090-12/13/14。
- **目的**：核对 RoboRSIBench ASPIRE 官方接入文档是否能作为 VLA-Diag 的真实 RUA 前端，明确可直接复用的生命周期、观测、动作、计量和技能冻结边界，避免重复建设既有 `codex-044` host core；同时明确不能直接复用的官方评分边界。
- **设置**：官方文档页面 `https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/policy-library/aspire/` 及其 `api-policy`、`api-read`、`api-action`、`api-model`、`api-submit`、`api-runtime` 页面；ASPIRE 上游固定提交 `fa00f0ef2bc1d91d594b9aa502c22133c9f538f7`；仓库现有 `codex-044-rua-roborsibench-live-host` 作为 VLA-Diag 侧参考实现。
- **执行**：静态审查官方 `Policy(BasePolicy)` / `run_policy`、`api.read`、`api.robot.plan_*`、`api.action`、`api.done/give_up/reset/finish`、`api.model.*` 以及 Playground→Exam/技能冻结语义；输出 API 归属矩阵、接入判据和后续真实 IPC 任务。此步骤不启动第三方服务、不运行策略、不产生物理轨迹或模型成绩。
- **判据**：若官方接口能在不泄露特权状态、不接管最终判分、不混入 native VLA 分母的条件下映射到 VLA-Diag，则接纳为 RUA 前端；若缺少真实 Worker IPC 或物理 Exam，则只记录为适配通过/物理试验未开始，不声称真实 RUA 结果。

<!-- 开跑前计划提交；结果追加在下方。 -->
