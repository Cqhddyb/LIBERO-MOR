# VLA-Diag 跨模型四任务族共同核心评测与 Stage 7 物理节拍（Pace）双轨闭环实验（P0-6, P0-7）

> **总览对齐声明**：本实验严格遵照 [`EXPERIMENT_PLAN.md`](../../EXPERIMENT_PLAN.md)（`v1.0`，`79dc063`）第 1 节 `P0-6`、`P0-7` 与第 2 节“节拍与模型可比性”登记执行。全部模型统一运行于已冻结的四任务族核心清单 [`manifest_vla_diag_core_v1.json`](vla-diag-four-suite-core-probes/manifest_vla_diag_core_v1.json)（`20` 个独立源任务、`560` 条/模型，`manifest_sha256 = dfc176704701903435cc9c47ed66ec99d04c0229c9110f900c468bea7d382c84`），不修改既有 Manifest v2 或已完成历史结果，`libero_object` 任务 `7–9` 全程严格封存。没有真实 RUA 代理参与时不作任何 RUA 能力主张。

## 2026-12-23T00:03:00+08:00 | Claude | 步骤 01–04 | 计划

- **同步与冲突检查**
  - 基于 `origin/v2-dev@5c505ae` 登记，所有评测驱动、模型接口核验门禁、三档物理节拍（`Pace`）闭环执行器、纯 CPU 回放核验与自动 `Diagnostic Card` 汇总写入独立目录 `experiments/shared/vla-diag-multimodel-and-pace/`。
  - 计算资源严格优先调度空闲 `RTX 4090` 节点（`4090-13` 空闲卡 `1–7`、`4090-15` 空闲卡 `3–7`），每模型在实验报告与 `Diagnostic Card` 的 `provenance` 中如实披露显卡型号（`NVIDIA GeForce RTX 4090 24GB`）、精度、端地同机部署（无云端网络往返）、原生 `chunk_size`、重规划周期 `replan_horizon` 与输入模态契约。

- **实验目的与协议（对应 `P0-6`、`P0-7`、`P0-4`、`P0-9`）**
  1. **跨范式 `>= 8` 个代表模型四任务族共同核心子集主表（`P0-6`）**：
     - 从现有五哨兵（`INTACT-zero` `junhanpro@6bed47a`、`SmolVLA`、`OpenVLA-OFT` 四族权重、`π0.5`、`pi0-fast`）出发，按 [`artifacts/model_io_contracts.json`](../../artifacts/model_io_contracts.json) 扩展接入并核验新代表范式（优先 `CogACT-Libero`、`UniVLA`、`GR00T-N1.7-LIBERO`，备选补强 `MolmoAct2-LIBERO` / `TBD-VLA` / `AVA-VLA`），确保**至少 8 个真实加载权重并通过接口门禁的代表模型**完成同一 `560` 条四任务族核心清单；
     - 每个模型开跑前执行 **接口与非消费模态门禁（Gate 0.3）**：核实权重 SHA-256、图像分辨率/旋转约定、动作反归一化/夹爪二值化符号、分词器长度截断状态，以及声明 `uses_proprio=false` / 单视角 / 无语言模型在观测扰动下的 `max_abs_action_diff == 0.0`（通过后在 `Diagnostic Card` 显式标 `NC` 或 `NC (Single-View)`，绝不记为 `0` 分）；
     - 全部模型的评估轨迹均记录实执动作序列并通过 `CUDA_VISIBLE_DEVICES=""` 独立纯 CPU 子进程物理回放核验。
  2. **Stage 7 三档物理节拍（`Pace`）预登记闭环配对评测（`P0-7`）**：
     - 固定四任务族代表子集（每任务族 `2` 个包含动态接近/恢复与操作精度的源任务 × `5` 初态 = `40` 个配对基准条件/档位，含 `s0` 干净执行与 `C3a_displacement` 在线位移恢复以测量真实恢复反应时间）、固定 20 Hz 控制周期（每物理控制步预算 `Δt_ctrl = 50.0 ms`）与固定套件步数上限；
     - **三档物理节拍严格区分**：
       1. **Track A — 锁步执行（`Lockstep`）**：仿真器在策略推理期间暂停等待，同时用高精度单调时钟（`time.perf_counter_ns`）逐次记录真实 GPU 推理墙钟耗时 `τ_infer`（预热后稳态测量，严禁对无计时旧轨迹伪造延迟）；
       2. **Track B — 受控合成延迟注入（`Synthetic Latency Injection`）**：固定算法推理输出，在重规划边界显式注入受控等效控制步延迟 `d ∈ {2, 5}` 步（对应 20 Hz 下 `100 ms` 与 `250 ms`），剥离纯控制回路相位滞后效应；
       3. **Track C — 推理期间物理持续推进的真实节拍闭环（`Pace-Budgeted Real-Time Closed-Loop`）**：策略每次触发重规划推理耗时 `τ_infer` 时，物理环境按 `n_advance = ceil(τ_infer / 50 ms)` 个 20 Hz 控制步**在推理期间持续物理推进**！
     - **预登记队列耗尽、超时与重规划规则（Queue-Exhaustion & Replan Policy）**：
       - 若推理期间策略尚有未消费的上一块剩余前瞻动作缓冲（overlap lookahead queue），物理环境按序消费剩余缓冲动作；
       - **一旦动作队列耗尽（Queue Starvation）而当前新推理尚未返回**：控制器严格执行预登记**零速度保持＋维持当前夹爪开闭态（Zero-Delta Hold / Brake：`[0, 0, 0, 0, 0, 0, g_prev]`）**推进物理步（防止夹爪在悬空运输中意外松脱，同时真实计入全部推进步数预算 `steps`）；
       - 单次推理软超时上限预登记为 `2,500 ms`（`50` 个物理步）；新动作块返回时已过期的块首 `k_stale` 步按时戳对齐丢弃（timestamp-aligned head drop）或按模型原生队列策略消费，确保执行时观测年龄 `Observation Age` 被精确计量。
     - **统一报告指标**：`Lockstep SR`、`Synthetic-100ms/250ms SR`、`Pace-Budgeted SR`、`RTF`（总推理墙钟耗时 / 仿真物理时长）、决策延迟 `P50 / P95 / Max (ms)`、`>100 ms` 与 `>250 ms` 决策占比、执行时观测年龄（`Observation Age`，单位 ms 与控制步）、队列耗尽率（`Queue Starvation Rate`）及在线位移/脱手后的**恢复反应时间（`Recovery Reaction Time`，ms）**。

- **执行步骤**
  - **步骤 01**：提交并推送本预注册计划至 `origin/v2-dev`。
  - **步骤 02**：实现 `experiments/shared/vla-diag-multimodel-and-pace/`（多模型统一 `vla_diag_core_v1` 评估器、Gate 0.3 接口核验器、三档 `Pace` 20 Hz 物理持续推进闭环引擎、纯 CPU 子进程批量回放器及单测），本地单测全过并推送代码。
  - **步骤 03**：在 `4090-13` 与 `4090-15` 空闲 `RTX 4090` 卡上并行运行首批 5 个哨兵模型（`INTACT-zero`、`SmolVLA`、`OpenVLA-OFT`、`π0.5`、`pi0-fast`）的 `560` 条四任务族核心评测 + 三档 `Pace` 配对闭环 + 纯 CPU 回放。
  - **步骤 04**：在同一套 `4090-13` / `4090-15` 管线上完成 `>= 3` 个新增代表范式（`CogACT-Libero`、`UniVLA`、`GR00T-N1.7-LIBERO` 等，总计 `>= 8` 模型）的权重核验、`560` 条核心评测、`Pace` 配对闭环与纯 CPU 回放，运行 `diagnostic_card.py` 自动产出全部模型 `Diagnostic Card`、`Table 1` 多维主表与 `rank_stability_audit.json` 并提交推送。

## 2026-12-23T00:03:00+08:00 | Claude | 步骤 01–04 | 状态

计划已预注册，尚未开始多模型正式评测或 Pace 闭环运行。先提交并推送本计划至 `origin/v2-dev`。
