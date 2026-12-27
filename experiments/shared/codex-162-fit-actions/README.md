# Better average commands can hide errors at the instant of closure

[Log](../2026-12-28-codex-162-fit-actions.md) · [Design](design162.py) · [First four](pilot.json) · [Remaining 32](rest.json.gz) · [Results](card.json)

**All 24 matched comparisons improved gripper-sign agreement over the full
sequence. None of the 24 adapted sequences matched all eight signs around
the start of closing.** These are offline predictions on teacher observations,
not new grasps. They help explain why an evaluation needs separate measures of
average fit, transition timing and closed-loop performance.

## Matched comparison

Each row compares the unmodified model with the indicated adaptation on the
**same eight demonstrations of supervised targets**. The named object was not
the target in that row. Each of 12 demonstrations occurs in two rows. There
are six distinct starts. Do not count the three copies of the baseline column
as 24 independent runs. In the archival control the unmodified model completed
3/12 unique requests strictly, versus 0/8 for each new snapshot.

| Target withheld in adaptation | XYZ MAE | Rotation MAE | Correct sign / 1,872 | Strict in previous closed loop / 8 |
|---|---:|---:|---:|---:|
| Alphabet soup | .2115 → .1683 | .0316 → .0201 | 1,680 → 1,793 | 2 → 0 |
| BBQ sauce | .2176 → .1620 | .0199 → .0111 | 1,710 → 1,787 | 2 → 0 |
| Butter | .2175 → .1687 | .0309 → .0202 | 1,674 → 1,771 | 2 → 0 |

The overall XYZ error fell on 23/24 comparisons. During *lowering* it rose
on average in every row. Zero translation would have produced overall errors
of .1934, .1865 and .1935, respectively: even that crude control beats the
base on this metric. No-motion error is a scale reference, not a successful
policy. All distances here are **normalized commands**, not metres.

## Which side of the transition changed?

Correct gripper signs per side out of 32 (eight demonstrations × four steps).
Each cell compares unmodified → adapted. `t` is a zero-based command index.

| Withheld | t61–64 open | t65–68 close | t183–186 closed | t187–190 open |
|---|---:|---:|---:|---:|
| Alphabet soup | 16 → 27 | 32 → 6 | 0 → 16 | 32 → 32 |
| BBQ sauce | 4 → 30 | 32 → 3 | 0 → 9 | 32 → 32 |
| Butter | 12 → 27 | 32 → 4 | 0 → 10 | 32 → 32 |

The unmodified model often commanded closure *before* the teacher. After
adaptation the open command more often persisted *past* the switch. In the
paired counts, full-sequence agreement rose from 5,064/5,616 to 5,351/5,616,
but agreement in the four positions immediately after closure began fell from
96/96 to 13/96. Across the full 14-step close phase it fell from 336/336 to
210/336. The first four commands after the release switch agreed in all cases.
No sequence matched both transitions perfectly, including the baseline.

These are **not four independent decisions at contact**. The t61 query
supplies commands 61–70 and the t181 query supplies 181–190. No actual
contact feedback enters mid-chunk. A different valid trajectory could use
different timing. This probe does not establish that delayed closure caused
failure, that a particular architecture is defective or that a withheld target
was novel. The [original training control](../codex-152-target-rotation/README.md)
remains failed. No online result has been replaced.

## Verify or adapt

```sh
D=experiments/shared/codex-162-fit-actions
python "$D/card162.py"
python -m unittest discover -s "$D"
```

The [public scorer](../../../scripts/vla_diag_forced_actions.py) takes paired
consecutive `[T,7]` arrays of reference commands and raw decoded predictions
before clipping, and one phase per tick. `measure` records sign reversals;
`validate` checks an independently specified schedule, and `summarize` pools
verified sequences. A zero gripper is not credited for either sign. Select the
reference, sampling schedule, tolerance and candidate weights before scoring.

```python
from scripts.vla_diag_forced_actions import measure, validate, summarize

result = measure(teacher, proposed, phases, radius=4)
validate(result, phases, [(64, 'close'), (186, 'open')], radius=4)  # offsets inside 1:235
print(summarize([result], ['descend', 'close']))
```

The public recount checks receipts and historical outcomes, not raw data.
The [private runner](run162.py) uses the [verified codec](../codex-161-fit-contract/README.md),
A0 and the three fixed 300-update weights. Each query gets two views, state
and instruction, never the command or outcome. No network call at t0. Reset
at 1,11,…,231 with explicit standard normal noise seeded by `61621+t`, common
across models and demonstrations; retain ten outputs, four on the last query.
All 864 forward calls yielded 8,424 scored positions. A separate CPU process
recomputed all 36 scores from private proposals without a model. This is one
noise schedule on supplied views, not the unobserved trajectory that a
policy would produce. The historical runs used their own resets and seed.
