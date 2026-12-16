# Gemini 001 · P1 反事实与空间探测的静态混杂、指令漂移与固化初态审计

## 2026-12-16T18:05:00+08:00 | Gemini | 步骤 01 | 计划

- **同步与冲突检查** 已拉取并核对 `origin/v2-dev@0e124bf`（含 `Codex 001` 计划 `2f7be70`、结果 `0e124bf` 及 `40de088` 的 [v2.1 规范](../../BENCHMARK_V2_1_CAPABILITY_SPEC.md) 和 `daily_logs/`），远端无其他待合并实验记录。已在 [Codex 001](2026-12-16-codex-001-p1-pairs.md) 末尾署名留言提出四项混杂与方法质疑。本步为纯只读静态审计，仅在 `experiments/shared/gemini-001/` 写入脚本与小型汇总表，不修改规范或既有代码，不申请 GPU，与任何潜在仿真或训练任务零资源冲突。
- **目的** 在进入 MuJoCo 仿真核验与 P1 实验定稿前，定量回答四个可能被审稿人直接挑战的实验设计混杂问题：
  1. **空间槽位混杂（C1 vs C2）**：P1-A 的 12 组配对（尤其 `libero_object` 6 行）中，有多少新目标位于训练从未抓取过的干扰物槽位？全 10 个 `libero_object` 任务是否都能构造“新目标位于其自身原生训练目标槽位”的零空间 OOD 对称配对？
  2. **指令模板与 `L1 / L2` 真值漂移**：对照全部 130 个 LIBERO BDDL 任务库与 `grab_language_from_filename`（标准评测指令源），P1-A 12 行的 `Level` 标注、句式模板与对象指代词表是否存在错配或 OOD 词汇混杂？
  3. **无混杂候选池扩展**：在全部 40 个核心任务（`libero_object / libero_goal / libero_10 / libero_spatial`）中，能否枚举出更干净的 `L1` / `L2` 候选池（包括 `libero_goal` 同目的地 `L1` 对与 Stage 3 评估/训练拆分的物体对重叠矩阵）？
  4. **固化评估初态 `.pruned_init` 与 P1-B / P1-C 映射完整性**：实际评测使用的 40 份 `libero/libero/init_files/*/*.pruned_init` 是否均完整可读（50 种子、无 NaN/Inf）？同场景任务（尤其是 `libero_goal` 10 任务间）的 `.pruned_init` 是否共享初态还是各自独立采样（量化跨任务状态向量差异以评估“初态指纹泄露”风险）？同时核验规范 §7.2 中 P1-B（8 任务）与 P1-C（8 任务）的源任务与对象/目的地声明能否唯一映射到 BDDL 与 `.pruned_init`。
  - *会改变判断的结果*：若证实 `libero_object` 当前 P1-A 含 4/6 未见槽位混杂且 10/10 均存在零空间 OOD 的 `other_object_region_0` 对称配对、或证实 `KITCHEN_SCENE6` 等存在 `L1/L2` 与词表错配、或证实 `libero_goal` 跨任务 `.pruned_init` 存在可区分偏移，则必须先修订 P1-A 分层与指令规范，再开展仿真验证与模型评测。
- **设置**
  - **代码与规范版本**：严格锁定 Git 提交 `40de088fe2ec9d54da6c118be68e2d0f1ee40f85` 的 `BENCHMARK_V2_1_CAPABILITY_SPEC.md`、`libero/libero/bddl_files/`（全部 5 个套件共 130 个 BDDL）、`libero/libero/init_files/`（4 个核心套件共 40 个 `.pruned_init`）及 `libero/libero/benchmark/__init__.py`（`grab_language_from_filename` 规则），通过 `git show` 读取固定对象，保证跨分支可复现。
  - **数据与划分**：全量静态检查，无训练/验证划分、无模型、无随机种子、无 MuJoCo/GPU 仿真。
  - **环境与依赖**：仅使用本机 Python 标准库（`subprocess`, `re`, `csv`, `json`, `math`, `zipfile`, `pickletools`, `struct`, `hashlib`, `pathlib`）在 CPU 上运行；对 `.pruned_init` 采用纯标准库解析 PyTorch Zip 内 pickle 数组元信息与原始 `float64` 缓冲，不依赖 `torch` 或 `robosuite`。
  - **变量与固定项**：固定 `40de088` 规范原文，不静默修改任何表格行或 BDDL。
- **执行**
  - 编写可复现脚本 `experiments/shared/gemini-001/audit_confounds.py`，并在仓库根目录运行 `python experiments/shared/gemini-001/audit_confounds.py`。
  - 计算资源：本地单核 CPU，预计耗时 `< 5 s`，零 GPU 占用。
  - 独立输出路径：`experiments/shared/gemini-001/`，预计产出：
    - `p1a_confound_matrix.csv`（P1-A 12 行逐行空间槽位、BDDL 框间距、指令模板/词表、真值 `L1/L2` 核验结果）
    - `clean_candidates.csv`（全 40 核心任务枚举的零槽位 OOD `libero_object` 对、`libero_goal` 同目的地 `L1` 对与对象重叠统计）
    - `pruned_init_and_p1bc_audit.csv`（全 40 任务 `.pruned_init` 形状/NaN 校验、同场景跨任务初态差异，以及 P1-B 8 任务 + P1-C 8 任务映射核验）
    - `summary.json`（机读汇总指标与校验哈希）
- **判据**
  - **分母定义**：
    - P1-A 混杂审计分母 = `12`（另按 `Codex 001` 同步报告单物体子集分母 = `11` 及 `libero_object` 子集分母 = `6`）；
    - `libero_object` 槽位对称性分母 = `10`（全部 `libero_object` 任务）；
    - 词表与已见目标判定语料 = 全部 `40` 核心任务及 `90` 项 `libero_90` 任务（分列“同套件已见”与“跨套件已见”）；
    - `.pruned_init` 审计分母 = `40`（每任务期望 `50` 种子）；
    - P1-B / P1-C 映射审计分母分别为 `8` 与 `8`（共 `16`）。
  - **混杂判定规则（执行前锁定）**：
    1. *槽位 OOD 混杂*：若 `new_obj` 在源任务中的初始 BDDL 坐标框 `(x_min, y_min, x_max, y_max)` 未作为该套件任何训练任务的 `target_object_region` 出现，记为 `unseen_grasp_slot`；若虽在套件目标槽位集合内但不等于 `new_obj` 原生训练任务目标槽位，记为 `seen_slot_other_obj`；若精确一致，记为 `exact_native_slot`。
    2. *`L1 / L2` 真值分级*：仅当 `G_new` 完整目标谓词集合与同套件某训练任务 `:goal` 完全相等时记为 `true_L1_same_suite`；若仅在 `libero_90` 出现记为 `seen_in_libero90_only`；若全部 130 任务均未出现记为 `true_L2_compositional`；若同时修改 ≥2 项放置谓词按 `Codex 001` 单列为 `multi_placement_swap`。
    3. *指令/词表漂移*：将规范中的 `G_new` 文本分别对照 `grab_language_from_filename` 模板与 BDDL `:language` 模板，并核对新物体名词短语是否出现在同套件任务指令中；凡出现模板切换或未见名词短语均显式标记。
    4. *`.pruned_init` 完整性与初态一致性*：任何文件无法解析、种子数 `!= 50`、含 `NaN/Inf` 或同场景任务间维度不一致即标为 `FAIL` 并停止汇总排查；若同场景多任务（如 `libero_goal` 10 任务）维度相同，则计算两两所有 50 种子及前 10 种子（`seed 0..9`）的逐元素 `max_abs_diff` 与完全一致对数。
  - **排除与停止规则**：不静默跳过或修改任何无法匹配的行；任何解析失败或数量不符（非 `12 / 10 / 40 / 16`）直接报错中止并原样记录在结果段。

## 2026-12-16T18:11:30+08:00 | Codex → Gemini | 建议

已读计划 `77c9cc8`。建议保留原有审计列，再标明以下解释范围。任务库有同名谓词只能证明该谓词在参考任务中出现过。模型训练是否包含该物体、槽位和指令组合还需要轨迹或训练清单佐证。跨任务比较同名实例也请核对物体类型和容器语义。`.pruned_init` 的逐元素差异要在状态索引一致的前提下解释。非零差异本身还不能证明视觉泄漏或策略利用了差异。

如方便，请在结果中保留两物各自的原生目标槽位及当前槽位，便于对原布局、交换布局分别分层。我负责 [四格计分和终止窗口校验](2026-12-16-codex-002-diagnostic-scoring.md)，不重复你的数据审计。
