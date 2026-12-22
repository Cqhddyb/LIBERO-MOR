# VLA-Diag Core Suite v1 · 四任务族能力探针（C1–C5）、可审计物理验证器与自动诊断卡引擎（P0-1..P0-4, P0-9）

> **总览对齐声明**：本实验严格遵照 [`EXPERIMENT_PLAN.md`](../../EXPERIMENT_PLAN.md)（`v1.0`，`79dc063`）与 [`experiments/shared/README.md`](README.md) 登记执行。不修改既有 Manifest v2（`7df61473…`）、物理协议、计分口径或已完成五模型正式结果；`libero_object` 封存留出任务 `7–9`（`orange_juice`、`salad_dressing`、`tomato_sauce`）全程保持零读取、零渲染、零提示词、零训练、零评测。

## 2026-12-22T20:55:00+08:00 | Claude | 步骤 01–03 | 计划

- **同步与冲突检查**
  - 已执行 `git fetch origin --prune` 并同步至 `origin/v2-dev@79dc063`（[`EXPERIMENT_PLAN.md`](../../EXPERIMENT_PLAN.md) `v1.0` 已合入，无未合入远端分支或重叠实验）。
  - 所有新增套件清单、可审计物理验证器、自动 `Diagnostic Card` 生成器、聚类配对统计模块与单测统一写入独立目录 `experiments/shared/vla-diag-four-suite-core-probes/`；计算节点使用独立私有工作目录，不改动任何共享环境或历史产物。

- **实验目的（对应 `P0-1`、`P0-2`、`P0-3`、`P0-4`、`P0-9`）**
  围绕 [`EXPERIMENT_PLAN.md`](../../EXPERIMENT_PLAN.md) 锁定的核心科学问题——*“当两个策略的任务成功率相近时，能否通过可复现的物理干预，区分它们缺失的能力、失败的阶段，并预测哪种干预有效？”*——构建并通过物理可行性核验冻结 **VLA-Diag 四任务族核心诊断套件（`vla_diag_core_v1`）** 与 **自动化 `Diagnostic Card` 引擎**：
  1. **四任务族实质能力干预覆盖（`P0-1`）**：将核心能力干预从此前集中于 `libero_object` 抓放任务的局部探针扩展至 `libero_spatial`、`libero_object`（未封存子集）、`libero_goal`（含铰接抽屉、炉台与酒架）与 `libero_10`（双子目标长程操作）全部 **4 个任务族、20 个独立源任务**（每族 `5` 个独立源任务，每条件 `5` 个初态 `init 0..4`），且四族均包含配对的 `s=0` 零强度对照与能力干预分支。
  2. **按任务物理结构定制的 `C1–C5` 代表探针与准入审计（`P0-2`）**：不机械套用不适配的扰动，按各任务族物理约束设计并逐条件做碰撞、可达性、目标可辨识性与闭环见证检查，如实公布准入条件、排除项与独立源任务分母：
     - **`C1` 空间接地（`11` 个独立源任务：`5` `libero_spatial` + `5` `libero_object` + `1` `libero_10`，每条件 `5` 初态）**：
       - 在多异构物体场景（`libero_object` 5 任务、`libero_10` `LIVING_ROOM_SCENE5` 双马克杯）执行精确双物体 `qpos` 交换（`A ↔ B`），测试跨布局目标身份一致性；
       - 在双同构黑碗空间关系场景（`libero_spatial` 5 任务：`akita_black_bowl_1` 与 `akita_black_bowl_2` 外观同构，直接互换两碗不改变目标空间坐标）执行**保持空间关系谓词成立的目标碗＋参照物协同平移外推（`±10–12 cm`，跳出 `2 cm × 2 cm` 初始框并校验零初始碰撞、桌面边界与机械臂可达性）**，检验空间关系接地与固定坐标偏好。
     - **`C2` 反事实语言接地（`16` 个独立源任务：`5` `libero_spatial` + `5` `libero_object` + `4` `libero_goal` + `2` `libero_10`，每条件 `5` 初态）**：
       - 保持初始物理状态 `qpos` 与 `s=0` 逐位完全一致，仅将语言指令改绑至同场景在场的另一未封存合法目标或目标容器（如 `libero_spatial` 切换至同场景 `akita_black_bowl_2` 所在的真实空间关系指令；`libero_object` 切换至同场未封存配对物；`libero_goal` 在同场景四物＋柜/炉/架间改绑目标或目的地；`libero_10` 在双杯微波炉/左右盘任务上改绑目标或左右分配）；
       - 同步追踪新目标谓词 `G_new`（反事实跟随率）与原默认任务谓词 `G_old`（默认轨迹捷径率 `Shortcut Rate`），并在具备完整 `2×2` 四格的 `libero_object` 子集上输出首抓行为签名（`ABAB` 跨布局按目标身份选择、`ABBA` 与按指令选择原槽一致、`AABB` 与固定槽位偏好一致、`Mixed/No-Grasp`），**严格将可观测行为证据与内部机制假说区分表述**；无语言输入模型显式标记 `NC`。
     - **`C3` 闭环纠错与物理恢复（`8` 个独立源任务：`3` `libero_object` + `3` `libero_goal` + `2` `libero_10`，每条件 `5` 初态）**：
       - `C3a_displacement`（接近期在线目标位移）：末端首次进入目标 `12 cm` 邻域时，将目标沿桌面无碰撞方向水平平移 `8 cm`（`qvel = 0`），记录实际触发率、条件恢复完成率与重接近反应步数；
       - `C3b_dynamic_slip`（抬升后运输强制脱手恢复，与静态接管重置 `E4-static` 明确分列）：自然闭环执行中首次监测到目标被稳定抬升 `Δz >= 35 mm` 连续 `2` 步后，施加 `15` 步强制夹爪张开扰动（保留策略队列与状态，不重置模型）并核验 `slip_confirmed`（高度回落且末 `3` 步无目标手指接触），分别报告全体分母、触发率、确认脱手分母下的重抓率、重提率与最终完成率。
     - **`C4` 多模态感知依赖与非目标干扰配平（`8` 个独立源任务：四任务族各 `2` 个，每条件 `5` 初态，零物理状态篡改）**：
       - `C4a_exo_target_occl` vs `C4a_exo_bg_ctrl`：仅在外部 `agentview_image` 上对目标实时 3D 包围盒投影施加局部遮挡（腕部相机保持清晰），并**配对运行等像素面积的非目标桌面背景遮挡对照 `C4a_exo_bg_ctrl`**，剥离图像块伪影与真实外部目标视觉依赖；
       - `C4b_wrist_blackout`：仅将腕部 `robot0_eye_in_hand_image` 置零（外部相机保持清晰；单视角模型显式标 `NC / Single-View`）；
       - `C4c_proprio_offset`：仅在观测侧对 `robot0_eef_pos` 施加回合内恒定 `+6 cm` 传感器偏置（底层 MuJoCo `qpos` 零改动；经门禁核验 `max_abs_diff == 0.0` 的零本体消费模型显式标 `NC`）。
     - **`C5` 时序与多子任务进度记忆（`7` 个独立源任务：`5` `libero_10` 双子目标任务 + `2` `libero_goal` 任务，每条件 `5` 初态）**：
       - `C5a_transient_occl`（短时目标遮挡工作记忆）：`15` 步（`0.75 s`）干净预览后，在所有活动视角对目标施加 `25` 步（`1.25 s`）局部遮挡再完全恢复视觉；
       - `C5b_subgoal_interrupt`（子目标完成后中断与进度保持，仅在 `5` 个具有明确 `Subgoal 1 -> Subgoal 2` 谓词结构的 `libero_10` 任务运行）：在线监测到 `Subgoal 1` 首次达成瞬间触发 `20` 步（`1.0 s`）视觉遮挡中断，随后恢复正常观测，分别记录 `Subgoal 1` 到达率、中断后 `Subgoal 2` 条件完成率及**退回重复执行 `Subgoal 1` / 破坏已完成子目标的 Loop-Back 率**。
  3. **具备特权状态隔离和可审计能力的物理验证器（`P0-3`，*Auditable Physics-Based Verifier with Privileged-State Isolation*）**：
     - 策略/代理边界严格执行观测白名单（仅允许指令、剩余步数、双路 RGB 与 8D 本体，严禁源任务名、真值物体坐标、奖励、`done` 或仿真句柄跨界）；
     - 全部套件统一采用固定套件步数上限（`spatial=220, object=280, goal=300, libero_10=520`，20 Hz），绝不依赖环境 `done` 提前截断；
     - 统一物理事件计分：严格区分 `strict`（轨迹**最后 10 步**连续满足目标谓词且无受监测手指接触）、`relaxed`（末 10 步仅允许接触指定目标容器/支撑体）、`strict20`（**首次连续 10 步严格达标时刻 `t` 之后的接下来 20 步 `[t, t+20)` 持续严格保持**，显式并列可随访分母 `followed`）以及 `other_run3`（连续至少 3 步旁物手指接触）；
     - 在全部 20 个源任务上强制执行 **(a) 节点环境与资产哈希门禁**、**(b) `s=0` 零强度逐帧物理等价门禁（`max_qpos_diff == 0.0`、`max_obs_diff == 0.0`）** 与 **(c) `CUDA_VISIBLE_DEVICES=""` 纯 CPU 独立物理回放门禁**。
  4. **自动化 `Diagnostic Card` 生成器与任务聚类配对统计引擎（`P0-4`、`P0-9`）**：
     - 实现零人工拼表的统一转换器 `diagnostic_card.py`：输入任一模型的标准化逐回合事件 JSONL/JSON 与 `artifacts/model_io_contracts.json`，自动输出带完整分子/分母/任务溯源与产物 SHA-256 的 `diagnostic_card_<model>.json`、多维能力对照表 CSV/Markdown 及可视化图表脚本；
     - 内置按独立源任务聚类的配对 Bootstrap 95% 置信区间（`B = 10,000`）与删一任务族（leave-one-suite-out）/ Kendall's $\tau_b$ 排序稳定性检验；`NC`（接口不适用）、`Single-View` 与证据不足均显式单列，绝不当作 `0` 分或折算进单一总分。

- **执行步骤**
  - **步骤 01**：先单独提交并推送本预注册计划至 `origin/v2-dev`，回读确认远端同步且无冲突。
  - **步骤 02**：实现 `experiments/shared/vla-diag-four-suite-core-probes/`（套件生成器、特权隔离环境包装器、四族通用可审计物理验证器与 CPU 回放器、自动 `Diagnostic Card` 与聚类配对统计模块及完备单测/隐私门禁测试），本地单测全过并推送代码。
  - **步骤 03**：在已完成 `codex-020` 依赖对齐的隔离计算节点环境运行环境与资产门禁、20 源任务 × 5 初态全量 `C1–C5` 物理可行性（无初始穿模、无越界、谓词可辨识、`s=0` 逐位等价、闭环参考动作与纯 CPU 回放 100% 一致）审计，冻结 `manifest_vla_diag_core_v1.json` 与准入/排除报告并提交推送。

## 2026-12-22T20:55:00+08:00 | Claude | 步骤 01–03 | 状态

计划已预注册，尚未写入实现代码或运行节点可行性核验。先提交并推送本计划至 `origin/v2-dev`。

## 2026-12-22T23:40:00+08:00 | Claude | 步骤 01–03 | 完成与冻结清单核验报告

- **提交与单测核验（步骤 01–02）**
  - 步骤 01 预注册提交：`001f9ad`；步骤 02 实现提交：`e71753d`（并在 [`run_feasibility_audit.py`](vla-diag-four-suite-core-probes/run_feasibility_audit.py) 中补充 LIBERO `config.yaml` 标准键 `init_states` 到 `init_files` 的兼容回退）。
  - 本地单元测试 `python -m unittest discover -s experiments/shared/vla-diag-four-suite-core-probes -p "test_*.py" -v`：`11/11` 全部通过（覆盖四族 20 任务封存隔离、每探针 `>= 4` 独立源任务分母、策略观测白名单特权状态隔离、`C4a` 等像素面积无重叠背景遮挡、`strict` / `relaxed` / `strict20` + `followed` / `other_run3` 物理事件语义、`NC` 与 `Single-View` 非零化保留、`2×2` 首抓行为签名及任务聚类 Bootstrap / Kendall's $\tau_b$ 排序稳定性）。

- **全量 20 源任务 × 5 初态物理可行性与纯 CPU 回放门禁（步骤 03，`audit_passed = true`）**
  - 在已完成 `codex-020` 依赖对齐且关闭驱动多线程渲染优化（`__GL_THREADED_OPTIMIZATIONS=0`，`offsamples=0`，`MUJOCO_GL=egl`）的隔离计算节点环境执行 [`run_feasibility_audit.py`](vla-diag-four-suite-core-probes/run_feasibility_audit.py)，全部门禁一次通过：
    1. **封存隔离（`seal_audit`）**：4 套件各 5 个独立源任务（共 `20` 个独立源任务，每模型 `560` 条评估轨迹），`sealed_holdout_touched = false`，`sealed_prompt_strings_present = false`（`libero_object` 任务 `7–9` 零读取、零渲染、零提示词）。
    2. **零强度逐位物理等价（`s0`）**：`20/20` 源任务重置渲染确定性与包装器 `s=0` 物理状态及双路 RGB / 本体观测逐位一致（`s0_identity_bit_exact = 20/20`）。
    3. **`C1–C5` 逐探针物理准入与可辨识性**：
       - `C1_spatial`（`11` 个独立源任务，`55` 条/模型）+ `C1C2_swapped_B`（`5` 个 `libero_object` 源任务，`25` 条/模型）：`55/55` 布局无初始碰撞、满足桌面边界与最小间距，且 `libero_spatial` 协同平移后空间关系谓词 `100%` 保持成立；`9` 个含固定铰接家具（抽屉、炉台、酒架、微波炉）或同场含封存干扰物的任务已按物理原因显式记录排除。
       - `C2_rebind`（`16` 个独立源任务，覆盖全部 4 套件，`80` 条/模型）：`80/80` 初态与 `s=0` 的 `handover_state_sha256` 逐位一致，且初态下 `G_old` 与 `G_new` 均未提前满足、目标谓词互异可辨识；`4` 个需分布外复合抽屉句式或涉及封存物体的任务显式记录排除。
       - `C3a_displacement` / `C3b_grasp_slip`（各 `8` 个独立源任务，覆盖 `object` / `goal` / `libero_10`，各 `40` 条/模型）：全部初态均存在无碰撞 `8 cm` 在线桌面位移方向，且抬升后 `15` 步强制开夹与 `c3b_confirmed_drop` 监测闭环可触发、可恢复。
       - `C4a_exo_target_occl` / `C4a_exo_bg_ctrl` / `C4b_wrist_blackout` / `C4c_proprio_offset`（各 `8` 个独立源任务，四族各 `2` 个，各 `40` 条/模型）：`8/8` 满足外部目标遮挡与非目标背景对照像素面积精确相等（误差 `< 1e-6`），且零动作下底层物理终态哈希与 `s=0` `100%` 一致（零 `qpos` 篡改，`+6 cm` 本体偏置仅作用于策略观测侧）。
       - `C5a_transient_occl`（`7` 个独立源任务，`35` 条/模型）与 `C5b_subgoal_interrupt`（全部 `5` 个双子目标 `libero_10` 源任务，`25` 条/模型）：`5/5` 双子目标任务在接管初态 `Subgoal 1` 均未提前满足且可在线精确触发中断。
    4. **闭环参考见证与独立纯 CPU 子进程回放**：四任务族代表任务共 `15/15` 条闭环见证轨迹在 `CUDA_VISIBLE_DEVICES=""` 独立纯 CPU 子进程回放中 `cpu_replay_passed = 15/15`、`cpu_terminal_state_exact = 15/15`。

- **冻结产物与 SHA-256**
  - 规范哈希 `spec_sha256`：`c6c22c30b57dc7657317f53626de262424e7f95a1facbc93effc1607c08d42f4`
  - 冻结清单 [`manifest_vla_diag_core_v1.json`](vla-diag-four-suite-core-probes/manifest_vla_diag_core_v1.json)（`633,618` bytes）`manifest_sha256`：`dfc176704701903435cc9c47ed66ec99d04c0229c9110f900c468bea7d382c84`
  - 审计汇总 [`feasibility_audit_summary.json`](vla-diag-four-suite-core-probes/feasibility_audit_summary.json)（`24,721` bytes，零私有路径、零大文件）。
