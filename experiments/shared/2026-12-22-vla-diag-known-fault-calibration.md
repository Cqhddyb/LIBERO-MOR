# VLA-Diag 已知故障盲测校准与人工首抓/接触核验（P0-5）

> **总览对齐声明**：本实验严格遵照 [`EXPERIMENT_PLAN.md`](../../EXPERIMENT_PLAN.md)（`v1.0`，`79dc063`）第 1 节 `P0-5` 与第 2 节“诊断卡输出与校准”登记执行。复用已冻结的四任务族核心清单 [`manifest_vla_diag_core_v1.json`](vla-diag-four-suite-core-probes/manifest_vla_diag_core_v1.json)（`manifest_sha256 = dfc176704701903435cc9c47ed66ec99d04c0229c9110f900c468bea7d382c84`），`libero_object` 封存任务 `7–9`（`orange_juice`、`salad_dressing`、`tomato_sauce`）全程零读取、零渲染、零提示词、零评测。

## 2026-12-23T00:02:00+08:00 | Claude | 步骤 01–03 | 计划

- **同步与冲突检查**
  - 已同步至 `origin/v2-dev@5c505ae`（步骤 03 冻结四任务族清单 `manifest_vla_diag_core_v1.json` 已合入，无未合入远端改动或重叠实验）。
  - 所有校准注入代码、匿名盲评证据、冻结判定器、复算脚本、混淆矩阵与分层人工/运动学抽检产物统一写入 `experiments/shared/vla-diag-known-fault-calibration/`；全部闭环物理评测与纯 CPU 子进程回放优先在空闲 `RTX 4090` 节点（`4090-13` / `4090-15`）独立工作目录运行。

- **实验目的（对应 `P0-5`）**
  在真实多模型主表并表前，严格校准 **VLA-Diag 自动诊断卡（`Diagnostic Card`）与故障归因规则的灵敏度、特异度与证据边界**：
  1. **全维度单故障＋正常负对照＋复合多故障盲测注入**：在四任务族可完成闭环操作的参考控制器上，独立构建 **9 类单机制被试（1 类正常负对照 + 8 类机制故障）与 3 类双机制复合故障被试**：
     - `clean_normal`：无注入正常参考闭环系统（检验误报率 `False Positive Rate`）；
     - `fixed_slot_preference`：空间槽位固化（跨布局始终抓默认物理槽位 A，对应 `C1`/`C2` 四格 `AABB` 行为签名）；
     - `wrong_language_target_map`：指令目标映射错误（忽略 `C2_rebind` 反事实改令，持续执行原默认目标 `G_old` 捷径）；
     - `exo_camera_corruption`：外部相机通道损坏/失效（仅靠腕部近距视野，腕部遮挡 `C4b_wrist_blackout` 下崩溃，外部遮挡 `C4a` 相对背景对照无额外退化）；
     - `wrist_camera_corruption`：腕部相机通道损坏/过度依赖外部视角（外部目标遮挡 `C4a_exo_target_occl` 相对等面积背景对照 `C4a_exo_bg_ctrl` 显著崩溃）；
     - `proprio_offset_sensitivity`：本体状态偏置敏感/内部标定漂移（`C4c_proprio_offset` `+6 cm` 观测偏置下显著失准，物理初态无变）；
     - `stale_queue_no_replan`：旧动作队列残留/缺失在线重规划（静态 `s=0` 正常，接近期在线位移 `C3a_displacement` 触发后无法重路由重抓）；
     - `premature_open_no_slip_recovery`：提前开夹/缺失脱手重抓恢复机制（运输脱手 `C3b_grasp_slip` 确认掉落后零重抓/零重提）；
     - `decision_latency_stutter`：决策延迟超标（锁步 `Lockstep SR` 保持高位，但在 20 Hz 物理节拍受限闭环 `Pace-Budgeted SR` 下显著跌落，`>250 ms` 比例、观测年龄与恢复反应时间同步恶化）；
     - **多故障单列组（`multi_fault`）**：`fixed_slot_preference + premature_open_no_slip_recovery`、`wrong_language_target_map + stale_queue_no_replan`、`wrist_camera_corruption + decision_latency_stutter`（检验诊断卡能否同时检出多个并存缺陷，绝不强行坍缩为单一原因）。
  2. **开发/盲测样本严格物理隔离与哈希承诺（Commitment-before-Unseal）**：
     - 开发校准集（`dev_init = {0}`）仅用于固定规则阈值；
     - 独立盲测评估集（`blind_eval_init = {1, 2, 3, 4}`，每个故障类别跨多种子独立生成匿名被试 `subj_XXX`）由 `inject_and_mask.py` 输出**完全剥离故障标签与注入参数**的匿名诊断证据 `blind_evidence.json` 及加密盐值承诺 `commitment.json`（记录 `key.json` 的 SHA-256）；
     - 独立盲测分类器 `blind_predict.py` **仅读取匿名 `blind_evidence.json`** 输出预测标签集合（支持 `clean_normal`、单故障、多标签复合故障与 `insufficient_evidence` 拒判），并与**仅读取 `s=0` 干净终点成功率（Overall + 4 Suites Clean SR）的基线分类器 `endpoint_sr_baseline`** 同样本对比；
     - 预测锁定后再运行 `unseal_and_score.py` 校验 `sha256(key.json) == commitment.key_sha256`，自动计算单故障准确率（Exact Accuracy）、Macro-F1、9×9 混淆矩阵、正常负对照误报率（FPR）、无法判断/拒判比例（Abstention Rate）及多故障集合精确匹配率 / Jaccard 召回率。
  3. **纯 CPU 回放与首抓/旁物接触独立核验抽检**：
     - 随机分层抽取 `40` 条跨四任务族与各探针轨迹，在 `CUDA_VISIBLE_DEVICES=""` 纯 CPU 子进程中逐帧回放并核对 MuJoCo 底层 `data.contact` 几何接触对、双指夹持帧与目标质心抬升曲线，检验验证器 `first_grasp` 与 `other_run3` 自动标注与底层几何运动学真值的一致率及分歧记录。

- **执行步骤**
  - **步骤 01**：先提交并推送本预注册计划至 `origin/v2-dev`。
  - **步骤 02**：实现 `experiments/shared/vla-diag-known-fault-calibration/`（独立故障注入与匿名掩码器、冻结盲测判定器与仅终点 SR 基线、承诺解封计分器、分层首抓/接触几何复核器及完备单测），本地单测全过并推送代码。
  - **步骤 03**：在空闲 `RTX 4090` 节点（`4090-13`）运行完整闭环故障注入、纯 CPU 独立子进程回放、盲测预测与承诺解封计分，生成混淆矩阵 JSON/CSV/SVG 与抽检核验报告并提交推送。

## 2026-12-23T00:02:00+08:00 | Claude | 步骤 01–03 | 状态

计划已预注册，尚未开始故障注入与盲测运行。先提交并推送本计划至 `origin/v2-dev`。
