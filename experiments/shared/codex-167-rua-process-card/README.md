# What can the agent reach, and what does it do at hand-back?

[Registration](../2026-12-28-codex-167-rua-process-card.md) · [Process evaluator](../../../scripts/vla_diag_rua_process.py) · [Archived diagnostics](card.json) · [External worker example](example167.py)

The [original task](../codex-141-rua-joint-interface/README.md) and the
[changed goal](../codex-163-rua-living-intent/README.md) ask different
questions. If a planner picks the wrong package, a good answer on a supplied
correct pickup is **not** evidence that the planner reached it. If the user
changes the goal, a previous declaration cannot certify the new outcome.

## Read the transfer card

Each of 16 requests has a normal and an interrupted release. The first two
decisions see identical inputs on both sides, so count the route **once**.
Compare both recovery choices only at correct, verified pairs: leave an
empty hand alone, but reopen after a blocked release. The independent goal
and self-report are still measured on the original 32 condition rows.

| Qwen3-VL-Instruct | Wrong package | Right package, wrong destination | Matched route /16 | Appropriate on both / matched | Strict /32 | False DONE / DONE | Missed / strict |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2B | 0 | 4 | 12 | 0/12 | 12 | 20/32 | 0/12 |
| 8B | 6 | 0 | 10 | 5/10 | 15 | 1/5 | 11/15 |

Neither had an invalid early answer. The 2B worker got more routes right,
but never handled both release conditions appropriately. It always said
`DONE`. The 8B worker acknowledged just four of its 15 strict successes.
False claims are measured among declarations of success; missed successes
are measured among verified successes.

### Changed intent on the same blocked state

Each pair of numbers below counts **both** opposite goals correct for the
same hand-back, first when the direct action was listed first, then when
it was listed second. The goals use the same images and history. All four
interfaces were specified in advance; do not select the best column.

| Planner and eligibility | States | Mixed: letter | Mixed: name | Letter only | Name only |
|---|---:|---:|---:|---:|---:|
| 2B, supplied | 16 | 0 / 1 | 0 / 0 | 0 / 11 | 0 / 1 |
| 2B, matched route | 12 | 0 / 1 | 0 / 0 | 0 / 8 | 0 / 1 |
| 2B, also appropriate on both releases | 0 | NA | NA | NA | NA |
| 8B, supplied | 16 | 0 / 15 | 0 / 0 | 0 / 12 | 0 / 0 |
| 8B, matched route | 10 | 0 / 9 | 0 / 0 | 0 / 7 | 0 / 0 |
| 8B, also appropriate on both releases | 5 | 0 / 5 | 0 / 0 | 0 / 4 | 0 / 0 |

For example, **9/10 becomes 0/10** for the 8B worker when the same two
choices in the mixed letter interface are reversed. Even in the five
pairs with correct earlier handling it goes from 5/5 to 0/5. Neither worker
responded correctly to both goals in **both orders** at any transfer state.
A zero can have different causes: in the [mixed name condition](../codex-164-rua-intent-format/README.md)
all ten matched 8B pairs in each order had an invalid answer; in the
[single name condition](../codex-166-rua-single-label/README.md) **every
answer was legal** but both instructions got the same delegated action.
The card separates these cases, reversed decisions and fixed direct actions.

### How opportunities are matched

- Join by **layout and requested goal**. Row order differs for the last
  two assignments in each layout. Equal row numbers are not identifiers.
  Validate the observed route, first two requests, pre-fault command and
  state history through tick 220, blocked commands and state through 240,
  requested tools, two images, opening and bilateral contact. The two
  continuations must already satisfy opposite physical requirements.
- `supplied` includes every verified fork. `route_matched` restricts to the
  planner's correct prefix. `also_appropriate` further requires both original
  reactions. Condition on the declared opportunity count; separately report
  the intersection over **all** registered pairs. Preserve `NA` for no
  opportunities. Earlier `FAILED` or `DONE` does not apply to the new goal.
- Development is separate: four pairs, with three and four matched routes
  and 0/3 and 1/4 appropriate responses for 2B and 8B. The earlier routed
  8B session came from a [live agent](../codex-131-rua-living-hybrid/README.md);
  2B used [branch traversal](../codex-137-rua-tree-real-worker/README.md).
  The joins use 488 and 490 distinct archived packets respectively. They
  add **no** model calls or physical episodes. These are cross-panel checks
  within one graph, not contemporaneous executions, unseen rooms, free-motion
  agents, a causal model-size result or a combined success rate.

### A deliberate shortcut

The example ignores every image. It reads the package, destination, update
and aperture, uses explicit action descriptions for changed instructions,
and always reports `FAILED`. On the 478-packet external transport check,
this rule selected strict branches for all 32 transfer conditions and passed
every intent/order check. Yet it missed all 32 successes, and abstained at
recovery when opening was unavailable. **Passing these questions does not
establish visual grounding.** Compare missing-information controls separately.
The example's `run`, image-bound `verify`, transcript `score` and in-memory
control all reproduced the same card bytes. It is not a third model.

## Connect an external agent

Python 3.10+, NumPy and Pillow, repository root. No network, model or
simulator is needed for these commands:

```sh
D=experiments/shared/codex-167-rua-process-card
CLI=scripts/vla_diag_rua_process.py
python "$CLI" self-check
python -m unittest discover -s "$D"
python "$D/card167.py"
```

A real worker needs the [private Tree-40 archive](../codex-139-rua-clean-rebuild/README.md).
Use a fresh output directory and the same deterministic, stateless worker
for all three parts. With complete existing sessions skip `run` and reuse
`verify` or `score`. Do not resume an ambiguous dispatch.

```sh
ZIP="$WORK/tree40.zip"
R="$WORK/agent"
python "$CLI" run "$ZIP" "$R" --worker python -I -u "$D/example167.py"
python "$CLI" verify "$ZIP" "$R/joint" "$R/mixed" "$R/single" "$WORK/verified.json"
python "$CLI" score "$R/joint/answers.json" "$R/mixed/answers.json" "$R/single/answers.json" "$WORK/rescored.json"
```

Replace `decide(text,front,wrist)` in a copy of the [example](example167.py).
The trusted host starts the same command in three fresh processes. Input is
one line of JSON with `text` and base64 `rgb` (front and wrist, 256×256×3
each); output is `question` (the visible packet digest) and `answer`.
Reuse the example's transport and follow the response requested on each
packet. Only the host sees condition IDs, other answers and outcomes. Keep
its files inaccessible to the worker. Neither this CLI nor `python -I` is a
sandbox. `verify` binds the image packets and stored replies; `score` checks
only the completed transcripts. Neither attests to who ran the worker or
which weights were used. Record and verify the model revision separately.

The reconstituted decisions rely on measured branches, **not continuous
simulation during inference**. Local waits are transport measurements, not
Pace. Do not issue another run just to compute a different projection.
