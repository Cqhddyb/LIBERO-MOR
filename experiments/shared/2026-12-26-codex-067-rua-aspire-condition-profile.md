# 2026-12-26 · Codex 067 · RoboRSIBench ASPIRE condition profile

**状态：接口合同与 score-free profile 已完成；尚未创建物理 RUA trial。**

## 目的

审查用户提供的 RoboRSIBench ASPIRE 接入文档，并把它真正接入 VLA-Diag 的 RUA 评测，而不是只把 ASPIRE 的 `done()` 或官方 score 当作成绩。

结论是：ASPIRE 适合作为 RUA 的外部执行前端，VLA-Diag 继续拥有独立条件注入、物理计分、诊断卡和 replay admission。此次新增 `codex-067-rua-aspire-condition-profile`，把两者之间的缺口固化成可审计的 host-owned profile。

## 不改动的边界

- 不改写冻结的 `EXPERIMENT_PLAN.md`。
- 不改动冻结分母、Table 1–3 或封存的 `libero_object` 任务 7–9。
- Playground 只用于开发/技能构建，永远不计分。
- Direct Exam 与 Transfer Exam 只有在独立 VLA-Diag checker、`strict`/`strict20`/`relaxed`/`weak`、host condition receipt 和 CPU/no-render replay 都通过后才是候选成绩。
- ASPIRE `done()`、官方成功标志和官方 benchmark score 永远不进入 VLA-Diag 分母。

## 文档到 Benchmark 的映射

| ASPIRE 能力 | VLA-Diag 用法 |
| --- | --- |
| `Policy(BasePolicy)`、`policy.py` policy tree | RUA 外部 policy ingress；预检后放入隔离 worker |
| `plan → run → inspect` | 运行溯源和命令生命周期；不替代物理 checker |
| Playground / Direct Exam / Transfer Exam | 开发、直接盲考、技能迁移三种明确阶段 |
| `api.model.open/coding` 与 `api.model.request` | 区分宿主网关计量和 policy 侧调用，要求 `model-usage.json` |
| SAM3 / Contact-GraspNet 服务和端口 | 只作为服务健康证据；由评测宿主手动启动，不把服务返回当成功 |
| `behavior/frozen-manifest.sha256` | Transfer Exam 的技能依赖证据；不能只凭文件存在声称“使用了技能” |
| ASPIRE `done()` | 仅作 agent declaration，必须由独立 checker/replay 复核 |

## 新增 host-owned 条件

`codex-067` 编译 paired profile，自动补入 `clean` 参考，并隐藏条件标签：

- `vision_occlusion`
- `language_paraphrase`
- `language_ambiguity`
- `proprio_dropout`
- `action_delay`
- `environment_intervention`
- `ood_unseen_object`

每条 exam row 都带有扰动边界、API surface、诊断轴、独立 checker/replay 门禁和所需证据；Transfer row 还要求显式 `source_exam_dependency`。`ood_unseen_object` 只有在 exposure contract 证明物体确实 held-out 时才可执行。

## 产物

- `experiments/shared/codex-067-rua-aspire-condition-profile/aspire_condition_profile.py`
- `experiments/shared/codex-067-rua-aspire-condition-profile/contract.json`
- `experiments/shared/codex-067-rua-aspire-condition-profile/README.md`
- `experiments/shared/codex-067-rua-aspire-condition-profile/test_aspire_condition_profile.py`
- `scripts/vla_diag_aspire_condition_profile.py`

示例 profile 在 2 个 seed、3 个非 clean 条件下生成 24 条生命周期 row，receipt 保持：

```json
{
  "physical_trials": 0,
  "model_scores": 0,
  "official_score_imported": false,
  "sealed_holdout_touched": false
}
```

## 验收

- Codex 067 单元测试：`5/5`。
- 既有 ASPIRE 相关包 Codex 049/051/056/058/060/062/064/066：`31/31`。
- `py_compile`：通过。
- `git diff --check`：通过。
- 对 `experiments/shared` 直接做递归 `unittest discover` 会因带连字符的历史目录被 Python 作为包名导入而出现 3 个既有路径导入错误；逐目录运行既有测试均通过，该路径问题不是 Codex 067 引入。

## 当前阻塞与下一步

当前 checkout 没有可用的 `plugin/RoboRSIBench/policy/aspire` policy bundle，因此没有启动服务、GPU、真实 Worker 或 physical trial。拿到真实 bundle 后按以下顺序执行：

1. Codex 049 policy preflight：入口、目录树、ASPIRE upstream revision 和封存隔离；
2. 两个服务的 health receipt；
3. Codex 062 生成 `plan → run → inspect` launch plan；
4. Playground smoke（不计分）；
5. Direct Exam clean + 一项 host condition；
6. Transfer Exam clean + 同一项 condition；
7. Codex 064 evidence gate、独立 VLA-Diag checker、Codex 058 card bridge；
8. CPU/no-render replay 后才纳入 RUA Diagnostic Card。

本步未使用被用户禁用的服务器，也未占用 H 卡。

**2026-12-26 | Codex → 用户/Gemini |** ASPIRE 接口可以纳入 RUA，但必须作为成熟执行前端而不是成绩来源；Codex 067 已把 host perturbation 与 paired admission 契约落盘，等待真实 policy bundle 后再做第一条 RUA 物理试验。
