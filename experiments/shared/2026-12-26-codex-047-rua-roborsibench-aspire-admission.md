# Codex 047 · RoboRSIBench ASPIRE 接入审查与 RUA 评测适配

## 2026-12-26T11:32:18+08:00 | Codex | 步骤 01 | 计划

- **同步与冲突检查**：已同步 `origin/v2-dev@6b0d20b`。阅读 `EXPERIMENT_PLAN.md`、Codex 033/036/038/044 的 ASPIRE 适配记录；本步只新增审查记录和机器可读接口矩阵，不改写三方冻结总览，不读取 `libero_object` 任务 7--9，不占用被用户保留的 5090D-2/3/4/5、5090-12/13/14。
- **目的**：核对 RoboRSIBench ASPIRE 官方接入文档是否能作为 VLA-Diag 的真实 RUA 前端，明确可直接复用的生命周期、观测、动作、计量和技能冻结边界，避免重复建设既有 `codex-044` host core；同时明确不能直接复用的官方评分边界。
- **设置**：官方文档页面 `https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/policy-library/aspire/` 及其 `api-policy`、`api-read`、`api-action`、`api-model`、`api-submit`、`api-runtime` 页面；ASPIRE 上游固定提交 `fa00f0ef2bc1d91d594b9aa502c22133c9f538f7`；仓库现有 `codex-044-rua-roborsibench-live-host` 作为 VLA-Diag 侧参考实现。
- **执行**：静态审查官方 `Policy(BasePolicy)` / `run_policy`、`api.read`、`api.robot.plan_*`、`api.action`、`api.done/give_up/reset/finish`、`api.model.*` 以及 Playground→Exam/技能冻结语义；输出 API 归属矩阵、接入判据和后续真实 IPC 任务。此步骤不启动第三方服务、不运行策略、不产生物理轨迹或模型成绩。
- **判据**：若官方接口能在不泄露特权状态、不接管最终判分、不混入 native VLA 分母的条件下映射到 VLA-Diag，则接纳为 RUA 前端；若缺少真实 Worker IPC 或物理 Exam，则只记录为适配通过/物理试验未开始，不声称真实 RUA 结果。

<!-- 开跑前计划提交；结果追加在下方。 -->

## 2026-12-26T11:42:00+08:00 | Codex | 步骤 01 | 完成

- **执行依据**：计划已推送到 `origin/v2-dev@4af3874`。静态核对 RoboEvolve 文档中的 ASPIRE policy library、`BasePolicy / SimplePolicy`、任务/观测、动作/规划、模型计量、重置/提交和运行时回执页面；同时对照仓库现有 `codex-033`、`codex-036`、`codex-044` 实现，避免重复建设。
- **结果**：结论为 **接纳**。ASPIRE 适合用作 RUA 的成熟前端/Worker 运行时，而不应替代 VLA-Diag 的物理环境和判分器。
  1. `Policy(BasePolicy)` + `run_policy` 可作为真实 RUA worker 入口；`interact()` 是可插入的策略循环，适合把现有 RUA agent 接到 host IPC。
  2. `api.read` 的批量原子权限、同帧读取、`capture_ref`/编码附件和 `FRAME_EXPIRED` 语义可直接映射到 host-owned observation gate。
  3. `api.robot.plan_ee` / `plan_motion` 只产生规划回执，`api.action` 才进入受限动作执行；因此可同时保存计划、请求步数、准入步数、实际执行步数、预算和执行后观测引用。
  4. `done`/`give_up` 是代理声明，`reset`/`finish` 是 Playground 生命周期；Exam 禁止重置并从冻结版本独立运行，正好支持“开发阶段形成技能、冻结阶段检验泛化”的 RUA 设计。
  5. `api.model.open/coding` 与 `api.model.request/attempt` 区分网关会话和策略侧外部服务计量，能补齐我们需要的 real-clock、inference-wait、provider retry 和 usage evidence。
  6. `behavior/frozen-manifest.sha256`、`plan.json`、`ports.json` 和 policy evidence 能提供技能继承、服务配置和运行溯源。
- **机器可读产物**：[`codex-047-rua-aspire-admission/contract.json`](codex-047-rua-aspire-admission/contract.json)、[`README.md`](codex-047-rua-aspire-admission/README.md)；7/7 contract tests 通过。
- **评分边界**：ASPIRE 的 `api.done()` 或官方 `report.json` 不直接成为 VLA-Diag 成功。正式记录仍采用 `agent_done AND independent_vla_diag_check`，并由 VLA-Diag 独立产生 `strict`、`strict20`、`relaxed`、`weak`、旁物接触、terminal hold、CPU/no-render replay 和最终分母。`physical_trials = 0`、`model_scores = 0` 保持不变。
- **尚未完成**：还没有导入真实 `policy/aspire/policy.py`、没有真实 Worker↔VLA-Diag IPC、没有启动 SAM3/Contact-GraspNet、没有跑非封存任务 Exam；因此本步不是 RUA 结果，也不声称真实 ASPIRE 能力。

### 适配决策

- **可以利用，而且应当作为首选 RUA 接入层**：它解决了我们此前自定义桥接中最薄弱的 Worker 生命周期、Playground→Exam、skill freeze、观测权限和模型调用计量问题。
- **不能直接复用的部分**：RoboRSIBench 官方成功率、官方 Check、官方任务分母、官方 skill score 均不进入 native VLA leaderboard；ASPIRE 的环境/工具只能通过 VLA-Diag host 的授权接口看到。
- **下一步真实接入顺序**：
  1. 导入并 hash-pin 官方 ASPIRE policy tree，确认 `policy.py` 与上游提交一致；
  2. 实现真实 Unix-socket `run_policy` worker↔host bridge，先只允许一个非封存 LIBERO task；
  3. 手工启动并健康核验 SAM3/Contact-GraspNet（若该策略实际使用），保存端口、服务版本和健康回执；
  4. 运行 1 个 Playground smoke + 1 个冻结 Exam seed；
  5. 由 VLA-Diag 独立 Check/replay 复核后，才扩展到 RUA 诊断电池与跨模型比较。

状态：`ADMISSION_ACCEPTED_STATIC_ONLY`；`physical_trials=0`; `model_scores=0`。

### 验证补充

- `experiments/shared/codex-047-rua-aspire-admission`: 7/7 通过。
- `experiments/shared/codex-044-rua-roborsibench-live-host`: 6/6 通过。
- 从 `experiments/shared` 根目录做统一 `unittest discover` 时，3 个既有目录测试因其模块按“目录作为当前工作目录”导入（`blind_predict`、`expansion_contract`、`pace_engine`）而被 Python 3.14 根发现器报 `ModuleNotFoundError`；这不是本步改动引入的回归。按各实验目录约定分别执行后，本步相关测试全绿。
