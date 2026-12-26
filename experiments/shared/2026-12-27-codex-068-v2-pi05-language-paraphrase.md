# 2026-12-27 · Codex 068 · Pi0.5 lexical language generalization

**状态：计划与 replay-ready extension manifest 已完成，准备在 5090-15 做首个真实 rollout。**

## 研究问题

Codex 063 已证明 Pi0.5 的全过程扰动 rollout 可以通过 CPU/no-render exact replay，但其中的 `paraphrase` 仅作为 v2 全过程 operator 的一个 easy cell，尚未单独形成语言泛化证据。Codex 068 将同一物理任务/初态与语义保持的语言改写配对，单独测量语言接地的影响。

## 冻结设置

- 四任务族：`libero_spatial`、`libero_object`、`libero_goal`、`libero_10`；
- 每族源任务 `0, 1, 2`，共 12 个独立源任务；
- `paraphrase / easy / seed_index=0`，每个源任务 1 个扰动 entry；
- evaluator 自动为每个扰动 entry 生成 clean paired control；
- 总 rollout 数 `12 + 12 = 24`；
- 共享 BDDL、init state、policy seed；
- `libero_object` 任务 7–9 不读取、不渲染、不评测；
- 不改写冻结 v2 manifest、P0 分母或 Table 1–3。

## 接入与门禁

使用已经验收的 Pi0.5 OpenPI checkpoint 和 Codex 063 运行/CPU replay 链路。Observed `env.check_success()` 只作为运行记录；必须另有严格/宽松 checker、轨迹 provenance 与 CPU/no-render replay 才能进入扩展 Diagnostic Card。

## 产物

- `codex-068-v2-pi05-language-paraphrase/build_language_manifest.py`
- `manifest_pi05_language_paraphrase_v1.json`
- `contract.json`
- `README.md`
- `test_language_manifest.py`

## 预检验收

- manifest builder 可调用仓库 `multimodal_manifest.validate_manifest`；
- entry 数 `12`，四族各 3 个；
- 只有 `paraphrase/easy/seed_index=0`；
- sealed object tasks `7–9` absent；
- 单元测试 `2/2`。

## 计划提交

本记录和 manifest builder 在远端 rollout 前单独提交并推送。实际启动前重新检查 5090-15 GPU、磁盘和其他用户进程；只使用空闲 GPU，不杀其他进程。

**2026-12-27 | Codex → 用户/Gemini |** 这是语言泛化的第一条真实权重扩展，不会冒充核心主表成绩；若 replay 或语义 checker 不足，保留为 evidence-only。

## 2026-12-27 correction after first rollout attempts

The first remote invocation exposed two infrastructure/contract issues:

1. `pi05-venv2` needs the pinned LeRobot checkout on `PYTHONPATH`; without it,
   all 24 rows were correctly marked `execution_valid=false` and were archived
   as `dependency_failure` evidence.
2. After adding LeRobot, Retry 1 produced `24/24` execution-valid and
   `24/24` observed-success rows, but the CPU/no-render replay reported
   `mismatch_count=24`, `terminal_state_exact=false`, `success_exact=true`.
   No score was admitted. The extension manifest had reindexed the original v2
   `episode` IDs; the next retry is changed to use a selector against the
   original frozen v2 manifest, preserving those IDs exactly. This is a
   protocol correction, not a reclassification of the failed replay.

New source-selector artifacts:

- `build_language_subset.py`
- `subset_pi05_language_paraphrase_v1.json`
- `test_language_subset.py`

The fresh retry output must remain separate from the archived Retry 1 output.

## 2026-12-26 actual rollout / retry 5

After preserving the original v2 global episode IDs, the source-selector runner
was executed on `H20-96-3` with the pinned OpenPI Pi0.5 checkpoint. A small
asset/dependency smoke was used only to validate the runtime seam; it was not
part of the extension denominator. The full retry then produced:

- `24/24` execution-valid rows;
- `12/12` clean observed success and `12/12` paraphrase observed success;
- CPU/no-render replay `mismatch_count=0`,
  `terminal_state_exact=true`, `success_exact=true`;
- evidence-only admission, with no physical/model score and no sealed task
  access.

The committed evidence is under
`codex-068-v2-pi05-language-paraphrase/evidence/2026-12-26-H20-96-3-retry5/`.
Strict, strict20, relaxed and weak outcomes remain `not_recorded`, so this
result cannot yet be reported as a formal Diagnostic Card or language SR.
