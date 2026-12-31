# Codex 351 · ASPIRE-shaped真实外部 Worker IPC smoke

## 2026-12-31T19:10+08:00 | Codex | 01 · 登记与实现

### 目的

Codex 044 已经验证 RoboRSIBench/ASPIRE host API 的进程内语义，但还没有证明一个真实外部 `Policy(BasePolicy)` worker 能在进程边界上被接入。受用户提供的 外部接口经验与公开的 RoboRSIBench 接入文档启发，本步补齐 score-free 的外部 IPC smoke，重点验证：

- Policy(BasePolicy) / `policy.py` 入口声明；
- host → worker 只发送 task binding、授权观测和连续动作 schema；
- 不发送 evaluator state、成功谓词、特权状态或官方分数；
- worker 回执与 request ID、连续动作向量绑定；
- wrong request、skill-only action、超时和 unsolicited stderr 失败关闭；
- unknown/timeout 不重试、不计分。

### 非目标与不变量

- 不启动官方 RoboRSIBench runtime、SAM3、Contact-GraspNet 或仿真；
- 不使用 GPU，不读取封存 `libero_object` 任务 7–9；
- 不修改冻结分母、Stage 8/9、`EXPERIMENT_PLAN.md` 或 native VLA 主表；
- 不把 IPC 成功写成模型能力、RUA 成绩或官方 ASPIRE 分数；
- 真实外部策略、真实物理任务和服务健康检查必须另行登记。

### 交付物

```text
experiments/shared/codex-351-rua-aspire-ipc-smoke/
  README.md
  rua_aspire_ipc_smoke.py
  policy_worker.py
  test_rua_aspire_ipc_smoke.py
```

### 验收结果

- 真实独立 subprocess smoke：`3` 帧，`Policy(BasePolicy)`，连续动作，干净退出；
- score boundary 保持：`physical_trials = 0`、`model_scores = 0`、`official_aspire_score_claimed = false`；
- 负例测试：wrong request ID、skill-only action、worker timeout、无重试；
- 单测：`5/5 OK`。

### 下一步

只有本步和 Codex 350 通过后，才允许把一个真实外部 RUA policy tree 以新的 manifest 接入同一 host，再经过服务健康回执、独立物理 Check、strict/strict20/relaxed/weak 和 CPU/no-render replay，才可进入 349C 的真实物理实验。
