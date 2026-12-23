# VLA-Diag 已知故障盲测校准与人工首抓/接触核验（P0-5）

> **总览对齐声明**：本实验严格遵照 [`EXPERIMENT_PLAN.md`](../../EXPERIMENT_PLAN.md)（`v1.0`，`79dc063`）第 1 节 `P0-5` 与第 2 节“诊断卡输出与校准”登记执行。复用已冻结的四任务族核心清单 [`manifest_vla_diag_core_v1.json`](vla-diag-four-suite-core-probes/manifest_vla_diag_core_v1.json)（`manifest_sha256 = dfc176704701903435cc9c47ed66ec99d04c0229c9110f900c468bea7d382c84`），`libero_object` 封存任务 `7–9`（`orange_juice`、`salad_dressing`、`tomato_sauce`）全程零读取、零渲染、零提示词、零评测。

## 2026-12-23T00:02:00+08:00 | Claude | 步骤 01–03 | 计划

- **同步与冲突检查**
  - 已同步至 `origin/v2-dev@5c505ae`（步骤 03 冻结四任务族清单 `manifest_vla_diag_core_v1.json` 已合入，无未合入远端改动或重叠实验）。
  - 所有校准注入代码、匿名盲评证据、冻结判定器、复算脚本、混淆矩阵与分层人工/运动学抽检产物统一写入 `experiments/shared/vla-diag-known-fault-calibration/`；全部闭环物理评测与纯 CPU 子进程回放统一在空闲 `NVIDIA GeForce RTX 4090 (24GB)` 节点独立工作目录运行。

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
  - **步骤 03**：在空闲 `NVIDIA GeForce RTX 4090 (24GB)` 节点运行完整闭环故障注入、纯 CPU 独立子进程回放、盲测预测与承诺解封计分，生成混淆矩阵 JSON/CSV/SVG 与抽检核验报告并提交推送。

## 2026-12-23T06:55:00+08:00 | Claude | 步骤 01–03 | 执行结果与核验结论

- **参考闭环控制器几何修复（Rim-Grasp & Offset-Compensated Placement）**
  - **根因诊断**：审计确认四任务族 MuJoCo 碰撞网格、物体初态与**具备特权状态隔离的可审计物理验证器（Auditable Physics-Based Verifier with Privileged-State Isolation）**判定谓词 100% 健康。原合成参考控制器失败完全源于中空盛具（`akita_black_bowl` 碗沿外径 `9.4 cm`、直立马克杯 `porcelain_mug` / `red_coffee_mug`）几何抓取点缺陷：Panda 平行夹爪指垫中心距 `8.44 cm`（内侧净距 `~7.64 cm`），且 `eef_site` 旋转矩阵第 0 列 `site_xmat[:, 0]` 为手指闭合轴；对碗/杯质心正上方下压会导致双指撞击碗沿或杯柄弹开。
  - **修复与验证**：
    1. 在 [`calibration_spec_and_injector.py`](vla-diag-known-fault-calibration/calibration_spec_and_injector.py) 实现 `_rim_aware_grasp_pose()`（对直立马克杯选取背离杯柄侧杯壁单侧夹持并对齐径向闭合轴 `eef_xmat[:, 0]`，对中空碗自动检索无遮挡碗壁径向夹持点）与 `_receiver_surface_target()`（实时补偿抓取偏心量 `drop_eef_xy = rec_xy + (eef_xy - obj_xy)` 与锁存垂直净空 `latched_hold_dz`）；
    2. 修正 `fixed_slot_preference` 读取 `task_spec.c1_objects`，并在 `lift` 阶段添加 `not self.has_lifted and "premature_open_no_slip_recovery" not in self.faults` 门控以防止 `C3b_grasp_slip` 触发（`dz >= 3.5 cm`）后意外二次闭合；
    3. 在 [`diagnostic_card.py`](vla-diag-four-suite-core-probes/diagnostic_card.py) 与 [`blind_predict.py`](vla-diag-known-fault-calibration/blind_predict.py) 显式区分 `2x2` 四格行为签名（`ABAB` 跨布局目标一致、`AABB` 固定物理空间槽位偏好、`AAAA` 原默认目标锁定/忽略改令，均严格界定为跨布局首抓行为证据）并采用独立多标签判定规则；
    4. 5 个校准源任务（`spatial_00_between_plate_ramekin`、`object_03_chocolate_pudding`、`object_04_cream_cheese`、`goal_03_put_bowl_on_plate`、`l10_07_two_mugs_left_right_plates`）开启相机渲染实测 `clean_normal` `s0` **`5/5 (100.0%)` 严格成功且 `other_run3 = False`**，本地与远端单元测试 `17/17` 全过。

- **盲测哈希承诺与样本规模（[`commitment.json`](vla-diag-known-fault-calibration/commitment.json)、[`calibration_summary.json`](vla-diag-known-fault-calibration/calibration_summary.json)）**
  - 总物理执行轨迹：**`3,380` 条**（开发集 `12` 个被试 `init_0` 用于固定规则；独立盲测集 **`52` 个匿名被试** `init_{1,2,3,4}`，含 `36` 个单故障与正常负对照、`12` 个双机制复合故障、`4` 个探针缺失拒判对照）。
  - 解封前哈希承诺校验：**`commitment_verified = true`**
    - `blind_evidence_sha256`：`450ddc231039d1792d13260ced5b8034003cf770b7054f2b603b117505a1d193`
    - `ground_truth_key_sha256`：`e118ce358cd92d35620c5bac3119c1332d1faa9195e2706c9c8ba820a3b14e2c`
    - `predictions_sha256`（[`blind_predictions.json`](vla-diag-known-fault-calibration/blind_predictions.json)，`-I` 隔离进程仅读匿名证据生成）：`ad4ac93f39215b3b84b1c8070a73b8aef7cd7663fa51a47108e5978820aaa1bd`
  - 封存隔离核验：`sealed_holdout_touched = false`（`libero_object` 任务 `7–9` 零读取、零渲染、零评测）。

- **盲测校准主结果（[`confusion_matrix_9x9.csv`](vla-diag-known-fault-calibration/confusion_matrix_9x9.csv)、[`figure3_blind_calibration_confusion.svg`](vla-diag-known-fault-calibration/figure3_blind_calibration_confusion.svg)）**

  | 评测子集 | 指标 | VLA-Diag `Diagnostic Card` | 仅终点 `s=0` 成功率基线 (`endpoint_sr_only`) | 增益 / 对比 |
  | --- | --- | ---: | ---: | ---: |
  | **单故障 + 正常负对照 (`n = 36`，9 类 × 4 盲测种子)** | 精确匹配准确率 (Exact Accuracy) | **`100.0%` (`36/36`)** | `11.11%` (`4/36`) | **`+88.89 pp`** |
  | 单故障 + 正常负对照 (`n = 36`) | Macro-F1（9 类宏平均） | **`1.000`** | `0.022` | **`+0.978`** |
  | 正常负对照 (`clean_normal`, `n = 4`) | 误报率 (False Positive Rate) | **`0.0%` (`0/4`)** | `0.0%` (`0/4`) | 零误报（特异度 `100%`） |
  | **复合双故障单列组 (`multi_fault`, `n = 12`，3 组 × 4 种子)** | 故障集合精确匹配率 (Exact Set Acc.) | **`100.0%` (`12/12`)** | `0.0%` (`0/12`) | **`+100.0 pp`** |
  | 复合双故障单列组 (`n = 12`) | 平均 Jaccard 相似度 / 单因坍缩率 | **`1.000` / `0.0%`** | `0.000` / `0.0%` | 零单因坍缩，双缺陷全检出 |
  | **证据不足拒判对照 (`withheld_probe`, `n = 4`)** | 诚实拒判召回率 (`insufficient_evidence`) | **`100.0%` (`4/4`)** | `0.0%`（`100%` 强行猜测） | 探针缺失时零越界归因 |

  - **9×9 混淆矩阵特征**：全部 9 个类别（`clean_normal`、`fixed_slot_preference`、`wrong_language_target_map`、`exo_camera_corruption`、`wrist_camera_corruption`、`proprio_offset_sensitivity`、`stale_queue_no_replan`、`premature_open_no_slip_recovery`、`decision_latency_stutter`）均取得 `TP = 4, FP = 0, FN = 0, Precision = 1.0, Recall = 1.0, F1 = 1.0` 的纯对角线归因；而仅依赖干净静态 `s=0` 终点成功率的基线因 8 类潜在机制缺陷在静态无扰动条件下同样保持高终点成功率，将全部 `32` 个带病被试漏判为 `clean_normal`。

- **纯 CPU 独立子进程物理回放与运动学接触抽检（[`cpu_contact_first_grasp_spotcheck.json`](vla-diag-known-fault-calibration/cpu_contact_first_grasp_spotcheck.json)）**
  - 跨四任务族分层抽检 **`n = 40` 条**轨迹（`libero_spatial: 2`、`libero_object: 20`、`libero_goal: 9`、`libero_10: 9`），在 `CUDA_VISIBLE_DEVICES=""` 纯 CPU 独立子进程中逐帧重放并比对 MuJoCo 底层 `data.contact` 几何接触对、双指夹持与质心抬升曲线：
    - 纯 CPU 回放通过率：**`40/40 (100.0%)`**，末态精确一致率 **`40/40 (100.0%)`**，评分一致率 **`40/40 (100.0%)`**；
    - 底层运动学质心抬升与验证器 `first_grasp` 标注一致率：**`40/40 (100.0%)`**，分歧数 **`0`**（`discrepancy_rate = 0.0`）。
