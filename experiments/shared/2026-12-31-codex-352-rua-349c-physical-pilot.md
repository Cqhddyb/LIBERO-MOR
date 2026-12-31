# Codex 352 · 349C Open-RUA Hybrid physical pilot registration

## 2026-12-31T19:25+08:00 | Codex | 01 · 物理试验前登记，不发键

在 Codex 349C 离线资格筛选通过、Codex 350 Open-RUA Hybrid 公平性契约通过、Codex 351 外部 `Policy(BasePolicy)` subprocess smoke 通过之后，登记下一步真实物理 pilot 的唯一输入集合。此次只登记，不启动仿真，不发物理键，不使用 GPU。

### 固定输入

来自 [349C 离线筛选](codex-349-rua-concurrent-host/transfer-screen.json)：

- `main / layout0 / companion3`；
- `kitchen / layout0 / companion4`；
- `study / layout2 / companion5`。

固定两套拟合动作库：`bank1_butter`、`bank2_chocolate_pudding`。这只表达动作示范阶段的监督来源，不能写成整模 zero-shot、架构缺陷或训练数据全覆盖证明。

### 计划矩阵

- 6 个固定目标侧请求；
- 2 套拟合动作库；
- 2 种宿主模式：`serial`、`concurrent_3host`；
- 共 24 个 deterministic planned cells；
- 每个 planned cell 有唯一 SHA-256 key，但全部 `issued = false`。

### 公平性与物理门禁

- 20 Hz、280 ticks、120 s 控制墙钟；
- 每 tick 一次新鲜共享观测；
- `instance_id/source_stamp/tick` 绑定；
- 两个独立 worker 进程；
- 连续动作向量，不接受 skill-only 输出；
- 相机读取、两侧等待和 dispatch 统一计时；
- unknown execution 保留，不重试，不计分；
- 独立 strict/strict20/relaxed/weak 裁判和 CPU/no-render 回放；
- 不读取、加载、渲染或评测 `libero_object` 7–9；
- 不使用 332 的结果，不按结果重新选择题目。

### 当前状态

- `physical_trials = 0`；
- `simulation_issued = false`；
- `scores_eligible = false`；
- `sealed_holdout_touched = false`。

[计划契约](codex-352-rua-349c-physical-pilot/contract352.json)、[机器可读计划](codex-352-rua-349c-physical-pilot/plan352.py)和 [README](codex-352-rua-349c-physical-pilot/README.md)均不授权真实运行。真实运行前还需要独立 execution commit、资源锁、服务健康回执和三方确认。
