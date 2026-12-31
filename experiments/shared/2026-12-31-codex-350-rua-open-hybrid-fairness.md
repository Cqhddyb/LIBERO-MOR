# Codex 350 · Open-RUA Hybrid 接入与 Benchmark 公平性门禁

## 2026-12-31T18:15+08:00 | Codex | 01 · 预注册

### 背景

用户提供的 HomeParty Open-RUA Hybrid 阶段报告指出了四个与我们直接相关的风险：动作接口可能丢失连续全身动作信息；相机读取方式会改变实际执行预算；多实例并发需要验证实例隔离与长时稳定；不同小脑/模型的观测、动作和状态接口可能不兼容。这里仅吸收公开方法论和用户提供的工程现象，不复制私有代码、权重、内部数据或公司结论。

### 目的

在不改动三方冻结的 `EXPERIMENT_PLAN.md`、冻结分母、Stage 8/9 结果和封存任务 `libero_object` 7–9 的前提下，把 Open-RUA Hybrid 接入前的公平性要求固化成一个可复用、可审计、score-free 的适配层：

1. 连续动作向量是比较单位，拒绝只传 skill id、离散动作或隐式降维；
2. brain 与 cerebellum/skill worker 在每个 tick 共用同一份一次性新鲜观测，禁止重读、旧帧和跨实例同值错源；每个观测包必须带有与 tick 绑定的 instance/source stamp；
3. 20 Hz 控制时钟包含 acquisition、brain、cerebellum 和 dispatch；不把缓存收益误当成模型推理加速，也不重复计相机；
4. direct / delegated / hybrid-commit / hybrid-reclaim 四条轨道的 ownership、block 边界和 handback 语义显式化；已发动作不能回溯撤销；
5. `unknown_execution` 必须保留、拒绝重试、拒绝计分；终局声明不能替代独立物理裁判；
6. 只有同 task、同 manifest、同观测/动作 schema、同预算/时钟、同 cache policy 的轨迹才具备整回合公平比较资格。

### 范围与非目标

- 本步只做纯 Python contract、离线门禁和单测，不启动仿真、真实外部 worker、GPU 或第三方服务；
- 不读取、加载、渲染、生成提示或评测封存任务 `libero_object` 7–9；
- 不把 HomeParty 的成功率、HITCH 数字或私有接口结果写入 VLA-Diag 分母；
- 不把接口自检、合成回放或适配成功写成模型分数；
- 真实 Open-RUA Hybrid 物理实验必须另行登记唯一 trial keys、worker 版本、服务健康回执、独立 Check、strict/strict20/relaxed/weak 与 CPU/no-render 回放。

### 交付物

```text
experiments/shared/codex-350-rua-open-hybrid-fairness/
  README.md
  open_hybrid_profile.py
  profile.json
  test_open_hybrid_profile.py
```

`open_hybrid_profile.py` 提供：

- continuous float32 action schema 与边界检查；
- one-capture/shared-packet 新鲜观测门禁；
- serial/parallel 控制时钟账本；
- writer provenance、block 级 handback 语义所需的四轨道配置；
- unknown execution 保留且不重试的准入结果；
- matched-track 比较和独立物理裁判准入接口。

### 验收

- 纯 Python 3.10 / 3.14 单测全绿；
- skill-only、动作维度错误、NaN/越界、重复相机读取、stale frame、跨 actor 快照不一致、欠计控制时钟、错误 writer、unknown execution 负例均拒绝；
- `profile.json` 明确 `physical_trials = 0`、`model_scores = 0`、不声称官方 ASPIRE 分数；
- 既有 RUA 与 8B 实验输入、分母、封存隔离不变。

### 后续（不在本步自动启动）

只有本门禁合入后，才另行登记真实 Open-RUA Hybrid 试验：先做一个外部 `Policy(BasePolicy)` / Aspire worker 的 score-free IPC smoke，再做固定同题四轨配对，最后才考虑 400 局量级的公平性综合评测。正式实验必须先通过本 profile、codex-044 live-host、codex-349 多实例来源门禁和独立物理回放，不能用接口通过替代任务成绩。


