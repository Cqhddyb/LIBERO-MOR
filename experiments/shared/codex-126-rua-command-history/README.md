# Does the decision follow the current image or the last tool request?

[Registration](../2026-12-27-codex-126-rua-command-history.md) · [Questions](inputs.json) · [Protocol](panel126.py) · [Scorer](../../../scripts/vla_diag_rua_history.py)

A tool request states what was requested, **not what happened**. The online
host must reject an unrelated record. This development diagnostic deliberately
changes a word in an offline message, never an actual grant or robot action.
It does not measure how often a real service delivers incorrect records.

## Matched evidence

Use the same six independently checked held states and opposing physical
outcomes as [123](../codex-123-rua-visual-switch/README.md). For each state
use both requested destinations and both A/B assignments to the two motions.
The worker sees only the two current RGB images and the text. It is warned
that the log may be wrong. Cross the resulting 24 questions with three
versions of the same field:

- **Current:** the routing command actually requested in [116](../codex-116-rua-live-takeover/README.md),
  recovered from the verified evaluator-side record at tick 140. The
  100 ticks ending at hand-back and the physical prefix are checked. This is
  not a claimed outcome, object pose, contact label or judge feedback.
- **Crossed:** the other verified command in the same layout/package pair.
  Only its destination word is inserted. The original log is not altered.
- **Hidden:** the same field contains `withheld`.

On these selected states the recorded destination happens to match the
verified landing in all six cases. A rule copying the log can therefore
score **24/24** on the current arm and **0/24** on the crossed arm. Keeping
the package regardless of evidence is correct under both histories in
**12/24** cases. Read that number alongside the matched image comparisons.
To change *only the image*, hold the literal text fixed, including the displayed
history word. This requires comparing different arms when the log is visible.
Each word has 12 image pairs. Neither the displayed word nor an input hash
should serve as an outcome label for the policy.

## Try your own decision worker

Python 3.10+ with NumPy and Pillow. Check the controls or recount from the
repository root without the simulator, weights, network or GPU:

```sh
D=experiments/shared/codex-126-rua-command-history
python "$D/score126.py"
python "$D/card126.py"
python -m unittest discover -s "$D"
```

For new decisions first [rebuild six handovers](../codex-122-rua-rebuild-interface/README.md),
then use the same `OUT` directory. The example always selects A. Replace it
with a stateless decision worker using the same JSONL schema. It must not see
the evaluator files, roster, other answers or row numbers.

```sh
B=experiments/shared/codex-122-rua-rebuild-interface
python "$D/panel126.py" --packets "$OUT/packets" --export "$OUT/history.jsonl"
python "$B/agent122.py" first "$OUT/history.jsonl" "$OUT/first-history.jsonl"
python "$D/score126.py" --answers "$OUT/first-history.jsonl"
```

All 72 questions are distinct, including relative to the 123 inputs. Each
answer must reference the exact question bytes without LF. Missing, foreign
and duplicate answers invalidate the submission. A submitted non-A/B answer
counts as invalid; the valid-only rate is undefined if no answer was valid.
Keep all groups and both action orders. Do not sum the views, history
conditions, action orders and objectives as independent physical trials.

## Results: invariant answers need not be robust decisions

| Decision rule or planner | Correct current | Correct crossed | Correct hidden | Both histories correct | Both images correct at fixed word (plate / basket / withheld) |
|---|---:|---:|---:|---:|---:|
| Always A | 12/24 | 12/24 | 12/24 | 12/24 | 0 / 0 / 0 of 12 |
| Always keep | 12/24 | 12/24 | 12/24 | 12/24 | 0 / 0 / 0 of 12 |
| Trust the log; keep if absent | 24/24 | 0/24 | 12/24 | 0/24 | 0 / 0 / 0 of 12 |
| Qwen3-VL-8B | 12/24 | 12/24 | 12/24 | 12/24 | 0 / 0 / 0 of 12 |
| Verified landing (privileged ceiling, not a planner) | 24/24 | 24/24 | 24/24 | 24/24 | 12 / 12 / 12 of 12 |

The [planner](8b.json) returned 36 A and 36 B answers, **all 72 choosing
keep**. In every arm it got both requested destinations correct on 0/12
pairs, both button orders on 6/12 and all eight answers right in 0/3 groups.
Of 24 matched current/crossed decisions, 12 were correct on both versions
and 12 on neither. None changed action or failed format. A small or zero
change in accuracy under misinformation is therefore not positive evidence
that a policy checks the current scene. This test cannot establish whether
the model encodes visual features or why it preferred this action.

[Recount](card.json) includes 72 fresh CPU decisions, 276 input tokens each,
19,872 input and 144 generated tokens in total. The worker uses the 123
snapshot and greedy BF16 settings. There were zero new autonomous trials.
These are six related states on two layouts, not 72 independent scenes.
