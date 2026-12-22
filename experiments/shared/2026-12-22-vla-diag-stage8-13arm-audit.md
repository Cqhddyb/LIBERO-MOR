# VLA-Diag Stage 8 十三臂干预有效性统一复核与边界审计（P0-8）

> **总览对齐声明**：本复核严格遵照 [`EXPERIMENT_PLAN.md`](../../EXPERIMENT_PLAN.md)（`v1.0`，`79dc063`）第 1 节 `P0-8` 与第 4 节证据边界登记执行：完整汇总并独立复算 Stage 8 全部 **13 臂**（基线 `Base_smol`、干净回放对照 `R0_ctrl`、`claude-003` 脚本示范三配方、`claude-004` 四臂三因子消融、`stage8-smolvla-onmanifold-bootstrap` 四臂同流形自举），完整并列报告**未见任务修复收益、四任务族干净保持、旁物接触（`other_run3`）、20 步严格保持（`strict20/followed`）与双重门禁失败项（`0/13` 通过双重门禁）**，绝不挑选单一最佳臂代替全表，亦不宣称动作同流形与前缀覆盖是充分必要条件。

## 2026-12-23T00:04:00+08:00 | Claude | 步骤 01–02 | 计划与完成

- **审计输入与溯源绑定**
  - 核心 48 条件未见任务（`libero_object[3..6]`）纯 CPU 验真结果表：[`experiments/shared/stage8-smolvla-onmanifold-bootstrap/onmanifold_core48.csv`](stage8-smolvla-onmanifold-bootstrap/onmanifold_core48.csv)
  - 四任务族 37 未封存任务 × 5 种子（`185` 回合/臂）干净保持结果表：[`experiments/shared/stage8-smolvla-onmanifold-bootstrap/onmanifold_clean_retention.csv`](stage8-smolvla-onmanifold-bootstrap/onmanifold_clean_retention.csv)
  - 封存隔离核验：全部 13 臂训练与评测均严格满足 `libero_object` 任务 `7–9`（`orange_juice`、`salad_dressing`、`tomato_sauce`）零读取、零渲染、零提示词、零训练、零评测。

- **执行步骤**
  - **步骤 01**：编写无副作用独立复算与制表脚本 `experiments/shared/vla-diag-stage8-13arm-audit/build_stage8_13arm_audit.py` 及单测 `test_stage8_13arm_audit.py`，从上述冻结 CSV 校验每一臂的分母、修复增益、干净保持差值、旁物连碰率与双重门禁布尔判定，自动导出论文 Table 3 完整 13 臂 CSV/Markdown 与 JSON 溯源摘要（含输入/输出 SHA-256）。
  - **步骤 02**：本地单测与隐私门禁通过后，追加复算结论并推送至 `origin/v2-dev`。

## 2026-12-23T00:17:00+08:00 | Claude | 步骤 01–02 | 完成与十三臂完整审计结论

- **独立复算与单测门禁**
  - 运行 `python experiments/shared/vla-diag-stage8-13arm-audit/build_stage8_13arm_audit.py` 与 `python -m unittest discover -s experiments/shared/vla-diag-stage8-13arm-audit -p "test_*.py" -v`（`2/2 OK`，零资源泄漏、零私有路径）。
  - 输入冻结产物 SHA-256 绑定：
    - `onmanifold_core48.csv`：`eb5411c1`（详见 [`stage8_13arm_unified_audit.json`](vla-diag-stage8-13arm-audit/stage8_13arm_unified_audit.json) `input_provenance.core48_sha256`）
    - `onmanifold_clean_retention.csv`：详见 [`stage8_13arm_unified_audit.json`](vla-diag-stage8-13arm-audit/stage8_13arm_unified_audit.json) `input_provenance.clean_retention_sha256`
  - 导出全表产物：[`table3_stage8_13arm_full.md`](vla-diag-stage8-13arm-audit/table3_stage8_13arm_full.md)、[`table3_stage8_13arm_full.csv`](vla-diag-stage8-13arm-audit/table3_stage8_13arm_full.csv)、[`stage8_13arm_unified_audit.json`](vla-diag-stage8-13arm-audit/stage8_13arm_unified_audit.json)。

- **十三臂完整复核要点（严格保留 `0/13` 双重门禁负结果与机制权衡）**
  1. **双重门禁总体结论**：全部 13 臂（含 2 个基线/干净回放对照臂与 11 个微调干预臂）中 **`0/13` 通过“未见任务实质修复 + 四任务族干净保持（`>=146/185` 且较 `R0_ctrl` 掉点 `<= 5.0 pp`）”双重门禁**，`sealed_holdout_touched = false`。
  2. **定向阶段修复的选择性有效性（未见诊断集 `libero_object[3..6]`，`Core-48` 纯 CPU 回放）**：
     - 接近接管空间换位（`E1`）：同流形自举 `onmanifold_drop_12p5` 将严格完成从 `Base_smol` `17/48`（`R0_ctrl` `25/48`）提升至 **`32/48`**（`strict20 = 39/39`），脚本换位 `R2_swap_ground` 与全前缀恢复 `C2_drop_full_6p25` 均达 `30/48`；
     - 静态脱手重抓恢复（`E4-static`）：`R3_drop_recov` 将重抓/严格完成从 `Base_smol` `13/48` / `9/48` 提升至 **`30/48` / `19/48`**，同流形 `onmanifold_drop_12p5` 与联合臂 `onmanifold_joint_swap_drop_12p5` 均达 **`17/48` 严格完成**，并将旁物连续接触 `other_run3` 从 `17/48` 压低至全场最低 **`2/48`（`-88%`）**。
  3. **干净保持与修复塑性的两类根因分离（不做充要条件过度宣称）**：
     - 冻结 VLM 仅训 `99.85M` Action Expert（`C4_joint_expert_12p5`）唯一通过干净保持门禁（`147/185 = 79.5%`，较 `R0_ctrl` `-3.24 pp`），但锁死了跨任务 `E1`/`E4` 修复塑性（`E1 20/48`、`E4 5/48`）；
     - 全参数微调中，异分布脚本 `oracle` 引起同域 `libero_object` 速度场多模态冲突，而同流形自举四臂虽保护了未见任务但因仅注入中后段（`t >= 37 / 131`、缺失 `t=0..36` 起步前缀）导致被注入开发任务 `dev 0–2` 起步坍塌（`0/15–2/15`）。动作同流形与 `t=0` 全前缀锚定仅作为 `P1-1` Stage 8B 的待检必要假说，绝不在正文中宣称为已证实充要条件。
