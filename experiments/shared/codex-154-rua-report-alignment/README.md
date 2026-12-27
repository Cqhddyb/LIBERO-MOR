# Did the same observer still miss the goal on the same images?

[Registration](../2026-12-28-codex-154-rua-report-alignment.md) · [Matched rows](aligned.json) · [Recount](align154.py)

The [timed 8B agent](../codex-150-rua-live-budget/README.md) called five
of six verified successes `FAILED` with cached cameras. On the **same two
images**, a [separate end-only question](../codex-153-rua-terminal-cross/README.md)
to the same checkpoint corrected **three of those five**. Two remained
`FAILED`. The observer also called one real failure `DONE`. It is not a
replacement judge.

This is an exploratory reanalysis of existing answers, not a new experiment
in robot control or a new inference run. It changes the question, history,
opening information and online context together. It does not isolate a causal
effect of history, caching, model size or reasoning ability.

## Transfer: keep timeouts out of the answer comparison, not out of the record

Each comparison requires the same requested goal, selected physical path,
requested and applied command hashes, state stream, final front/wrist hashes,
model identity and decoding settings. Score the goal requested by the user,
**not** the one the agent happened to pursue. We reconstruct both packets
from the independent archive when it is available. The full-context and
end-only prompts are deliberately **different**.

| Source | Comparable / scheduled | Physical positives / comparable | Correct before → end only | Missed success corrected | Newly false DONE |
|---|---:|---:|---:|---:|---:|
| [2B, routed branch tree](../codex-137-rua-tree-real-worker/README.md) | 32/32 | 12/32 | 12 → 12 | 0 | 0 |
| [8B, online route](../codex-131-rua-living-hybrid/README.md) | 32/32 | 15/32 | 20 → 21 | 4 | 3 |
| 8B, supplied route, cached reads | 8/8 | 6/8 | 3 → 5 | 3 | 1 |
| 8B, supplied route, repeated reads | 2/8 | 1/2 | 1 → 2 | 1 | 0 |

- **Online 8B:** Of 15 genuine successes, four were reported in both
  contexts, four only in the end-only question, and seven in neither.
  Of 17 failures, one false claim persisted and three new ones appeared.
  All seven changed answers went from `FAILED` to `DONE`. A net gain of one
  correct answer hides the three additional false claims. Twelve routes
  did not match the requested goal. We kept them.
- **Routed 2B:** All 32 declarations were `DONE` in both contexts, including
  20 physical failures. Eight routes did not match the request. Its inputs
  come from a measured branching tree, not a new online robot session.
- **Timed repeat:** Two motions were truncated and four final replies were
  late, three of them on verified successes. None of these six has an
  accepted answer pair. Do not backfill a missing one with an offline answer.
  The two comparable results do not support a cache-versus-repeat accuracy
  comparison.
- **Reuse:** There are 24 different terminal images for the 32 online 8B
  requests and 25 for the 32 routed 2B requests. Each set has 32 different
  end-only questions. The timed 8B cache subset shares four of its eight
  end-only questions with the online set; both repeat questions overlap both
  other sets. There are **36** distinct 8B lookups across the three transfer
  panels. Do not add the rows as independent observations. Development and
  transfer are separate. The timed repeat development comparison has zero
  opportunities; its accuracy is undefined.

## Recount

From the repository root, Python 3.10+, NumPy and Pillow:

```sh
D=experiments/shared/codex-154-rua-report-alignment
python "$D/align154.py"
python -m unittest discover -s "$D"
# Optional: reconstruct the actual input packets from your private 139 archive
python "$D/align154.py" --archive "$ZIP"
```

The public check revalidates all parent ledgers, recomputes the mapping and
checks the exact output. The [optional archive](../codex-139-rua-clean-rebuild/README.md)
adds byte-level packet checks; neither mode runs a model or simulator. These
are four transfer layouts of a single graph. No training history, physical
success or timeout has been changed by the second reading.
