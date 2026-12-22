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
