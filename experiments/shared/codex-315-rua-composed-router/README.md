# Does splitting the first decision help? / 把「是否重试」拆开问

[Registration](../2026-12-30-codex-315-rua-composed-router.md) · [Reusable rule](../../../scripts/vla_diag_rua_composed_router.py) · [Verified tables](matched.json) · [Reader](read315.py) · [Synthetic tests](test_composition315.py)

**The same supervisor rarely chose a necessary switch under both answer mappings when asked about an action. Asking where the object is and where it belongs gave 37 such pairs out of 107, versus zero for both single-question rules.** That improvement did not translate into a higher total with transport evidence than always waiting. This is a post-hoc comparison of recorded answers and physical paths, **not a live agent score**.

## What stays fixed

The [306 worker](../codex-306-rua-return-probes/README.md) saw actual front/wrist images after the first delivery. For each encoding, use one of the following rules **without** looking at the physical labels or the first dispatch:

1. **Retry:** take the model's answer to the action question.
2. **Mismatch:** retry if the model says the current and requested containers differ.
3. **Composed:** ask the model for the current bin without the goal and separately for the requested bin. Retry if the decoded bins differ. Neither answer comes from the judge. A tie in either answer is an invalid decision, not a wait.

The third rule needs two readouts, not the same inference cost. The goal-blind answer is shared between two instructions on the same frame. Direct and reverse were **separately queried** label mappings, never selected per trial. The only action comparison here is an offline lookup in the [four measured branches](../codex-293-rua-split-repair/README.md) with the second object's route **set by the evaluator**. No second model decision, execution time, or agent success is imputed.

## Hold the request fixed, change the first delivery

The transfer panel has 146 resets, two forced first deliveries and two user goals: 584 positions, or 292 pairs along each axis. [Eligibility](../codex-313-rua-required-switch/README.md) is set before the answers are matched. On 107 pairs, only waiting on the correct delivery and retrying on the incorrect one could yield two transport-witnessed finishes. Count both choices correct; **both codes** requires the same pair to qualify in each encoding, not an average or the smaller total.

| Rule | Direct / 107 | Reverse / 107 | Both codes / 107 | Both codes, strict / 44 | Both codes, same image and opposite goals, witnessed / 111 |
|---|---:|---:|---:|---:|---:|
| Retry | 0 | 12 | 0 | 0 | 0 |
| Mismatch | 12 | 14 | 0 | 0 | 3 |
| Composed | 38 | 64 | 37 | 33 | 61 |

Development stays separate: 4 resets, 16 positions. The same primary test has just 3 eligible pairs. Direct / reverse / both: retry 0 / 0 / 0, mismatch 1 / 0 / 0, composed 2 / 2 / 1. Pairs share resets. This is neither a new blind validation nor evidence about training data or an architecture.

## Track the price of unnecessary retries

For the composed rule, compare **all** transfer positions against waiting, not the selected opportunities. Of 291 already correct placements, 116 (direct) and 93 (reverse) would be retried. Of 291 misplaced ones, 161 and 198 would be retried. Two positions with unresolved placement remain in the denominator. Three and two invalid decisions respectively select no path.

| Outcome, coding | Wait / 584 | Gain | Lost to retry | Lost to tie | Matched / 584 | Net |
|---|---:|---:|---:|---:|---:|---:|
| Strict, direct | 280 | 106 | 4 | 2 | 380 | +100 |
| Strict, reverse | 280 | 70 | 45 | 1 | 304 | +24 |
| Witnessed, direct | 280 | 105 | 108 | 2 | 275 | −5 |
| Witnessed, reverse | 280 | 70 | 93 | 1 | 256 | −24 |

The witness requires transport evidence for every requested move, **including a retry**. Losing that witness does not imply the user goal was lost or an object was damaged. A correct decision need not mean two correct readings either: on confirmed placements the direct mapping got both bins right 325 times and both wrong 9 times; reverse got both right 394 times and both wrong once. Two wrong bins cancel in a binary comparison. Keep all three diagnostics: choice, final placement and evidence for the actions.

## Recompute / 复核

```sh
D=experiments/shared/codex-315-rua-composed-router
python -B -I -S -m unittest discover -s "$D"
python -B -I -S "$D/read315.py" verify
```

Python 3.10+, standard library. Expected canonical digest `824afaadd3afe6e6dbf00ba8230370d3ebe3eebfcfc820ad3e65ac4021e6611d`. The reader checks the [308 baseline](../codex-308-rua-retry-utility/README.md) and the 313 transfer opportunity digest. Its separate offset-based recount uses recorded logits and post-step physical events. For a new panel, authenticate logs first, then pass `locations[images]`, `questions[images,text]` and `reference(...)` rows to `summarize`. See `square()` in the test for a minimal example. The portable rule accepts decoded question fields only, not judge state.

**中文结论：** 同一模型拆问后，在必须做出相反选择的 107 对里，两套编码共同答对 37 对。但问法、计算开销与判断规则同时变化，不是架构实验。不能只看严格终态增加，也不能把搬运证据减少说成任务失败。若要证明在线收益，需让上层根据本次交还后的新画面自行决定第二去向，按相同预算复核每次委托和真实结局。
