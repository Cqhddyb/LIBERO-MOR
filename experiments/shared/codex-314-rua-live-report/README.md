# One RUA run, one participant report / 单次评测报告

[Registration](../2026-12-30-codex-314-rua-live-report.md) · [CLI](../../../scripts/vla_diag_rua_live_report.py) · [Full example JSON](example/report.json) · [Tests](test_report314.py)

This is a report for the controlled two-return skill task, **not** a free-form agent ranking. It joins the [verified host and clock card](../codex-312-rua-live-card/README.md) with [physically required switches](../codex-313-rua-required-switch/README.md). Read task outcomes before interpreting action selection. The two are not interchangeable.

![Named supervisor on 584 transfer positions. It retried all 291 correct and 291 wrong placements. Both first choices were correct in zero of the 44 strict same-instruction pairs requiring a switch, even though both second routes were correct in all 44.](example/report.svg)

## Try the real example

From the repository root, Python 3.10+ standard library. No downloads, simulator, model or GPU. The command below validates the [recorded named-skill participant](../codex-309-rua-named-skills/README.md), reconstructs both reports and checks both files in place. Omit `--verify` for a console summary alone.

```sh
python -B -I -S scripts/vla_diag_rua_live_report.py --example --verify experiments/shared/codex-314-rua-live-report/example
```

Expected canonical JSON digest: `66467d8d45852d59d35da55f26402c08be40bd6023ae00a18942f91616570ed7`. The example is a real completed transfer run with a forced first dispatch, fresh front/wrist frames, a Qwen3-VL-8B-Instruct supervisor and fixed geometry skills. It does not include the incomplete development session. Rechecking stored evidence does not rerun physics.

## Use your own supervisor

1. Use one host profile, [301](../codex-301-rua-live-entry/README.md) or [305](../codex-305-rua-live-camera/README.md), for the whole cohort. Save the trusted plan digest **at freeze**. Complete the host replay and your participant-specific checks. Do not expose the physical control bank or post-run reader to the worker.
2. Pass the original `ledger.json` and the saved digest, not a summary or a digest derived from the submitted file. `$OUT` is the completed host output. `my-report` must be a new directory. Do not reuse an experiment directory.

```sh
python -B -I -S scripts/vla_diag_rua_live_report.py --ledger "$OUT/ledger.json" --plan "$PLAN" --out my-report
python -B -I -S scripts/vla_diag_rua_live_report.py --ledger "$OUT/ledger.json" --plan "$PLAN" --verify my-report
```

3. Open `my-report/report.svg` for the single page and `my-report/report.json` for the denominators, timings by question, raw counts and parent digests. The SVG includes a plain-text description. A host self-test never produces a participant report. Use [the self-test reader](../codex-312-rua-live-card/README.md) for wiring checks. External worker provenance remains the submitter's responsibility.

## How to read it / 怎么读

- **交还**：实发的控制段是否按拍交还？平局后未发的一段不是漏交还。中断不补样，拒判不删分母。
- **任务**：严格末态、所有要求动作都有搬运见证的完成、低影响完成分别统计。三者不是互斥等级，不能相加；缺少某次动作见证不直接否决末态。
- **决策**：放对时的误重试和放错时的重试必须并列。示例救回 113/113 个有严格实测对照的机会，但 291 次已经放对时也全都重试了。
- **双过与切换**：`All pairs` 是两边都完成，`Required` 只看固定第二件物品应去位置后，两边分别只能等、只能重试的对照。`Choices` 核第一问、`Routes` 核第二问、`Full` 同时要求两问及两局实际完成。例中同指令 63/292 严格双过，但在 44 对必须切换的情形为 0/44，第二去向却为 44/44。条件分母不是新任务。没有机会的格子为 `N/A`。
- **时间**：控制墙钟已经包含相机与等回复。先逐局作差再取中位，不相加分位数。工作端内部耗时在单份宿主记录里不可用，不能把通信等待当推理。参见[公平性检查](../../../docs/vla_diag_rua_fairness.md)。

This is the same experiment as the earlier participant card, not an extra model, a new denominator or new calls. For two verified runs use [the paired reader](../codex-311-rua-live-interface-pairs/README.md) rather than subtracting two rounded scores.
