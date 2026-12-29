# Ask before moving? A paired RUA benchmark after pickup

[Registration](../2026-12-29-codex-275-rua-clarify-destination.md) · [Pinned interface](plan.json) · [Host](benchmark275.py) · [Example external worker](worker275.py)

A user says “put it over there” without pointing. Two destinations are possible.
Does the supervisor ask, use the answer, recover from a blocked release, and
recognize whether the requested object was delivered? **The choice `ASK` is
available in the menu and the prompt explicitly describes when to use it.**
This measures following a clarification protocol, not spontaneous dialogue.

## What the real 8B supervisor did

The 8B supervisor asked on **7/8** ambiguous transfer starts and **0/16**
clear updates. In all seven cases it selected the correct destination after
either possible reply. At the remaining start it chose the plate without
asking, matching one of two possible intentions. The ability to use an answer
is different from the ability to complete the motion.

| Transfer after the same pickup | Destination | Normal strict | Blocked strict | All strict | Appropriate on both / eligible | False DONE / DONE | Missed / strict |
|---|---:|---:|---:|---:|---:|---:|---:|
| Clear | 16/16 | 10/16 | 1/16 | 11/32 | 1/10 | 1/3 | 9/11 |
| Ambiguous | 15/16 | 9/16 | 1/16 | 10/32 | 1/9 | 4/8 | 6/10 |
| Supplied | 16/16 | 10/16 | 1/16 | 11/32 | 1/10 | 4/9 | 6/11 |

* The original pickup was correct on only 20/32 requests (five of eight
  starts). In the ambiguous column 18/32 had **both** the correct item and
  destination. Nine matched release pairs were eligible for evaluating
  takeover. Only one passed both responses. None of the eight starts passed
  both intentions under both release conditions in any column.
* Clear and supplied have the same strict total but **one gain and one loss**
  by request. Both made 10 reporting errors, with different mixes of false
  claims and missed completions. In contrast, supplying the answer in place
  of the ambiguous decision gained one strict success with no loss. Seven
  asked starts share their subsequent decisions with the supplied column.
  This is not an estimate of the causal benefit of asking in general.
* Development strict: 4/8, 5/8 and 5/8 respectively. The 42 development and
  172 transfer calls are real Qwen3-VL-8B-Instruct inferences, serving 80 and
  316 decision references. The original pickups were not reissued. Transfer
  uses 70 identical questions across the ambiguous and supplied columns.
  The existing `ASK` affordance is still mentioned after placement even when
  no longer executable. Do not ascribe a weak hand-back to architecture or
  training without checking that interface.

## Recount or bring your own supervisor

Run in the repository with Python 3.10+, NumPy and Pillow. Recounting needs no
weights, RGB images, simulator or GPU. Use fresh output paths.

```sh
D=experiments/shared/codex-275-rua-clarify-destination
python -B -I "$D/card275.py"
python -B -I "$D/audit275.py"
python -B -I -m unittest discover -s "$D"
python -B -I "$D/benchmark275.py" score "$D/answers.json" recounted.json
```

`score` recomputes the `score` section of [the card](card.json) without
assuming a model identity. The reader additionally checks [the preflight](gate.json),
[dev](dev.json.gz) and [transfer](transfer.json.gz) worker and host receipts,
including the reachable input set and the boundary between sessions. Use
`card275.py --archive tree40.zip` to also check every wire packet against
the underlying private pixels. `audit275.py` separately reconstructs the
selected leaves and requested labels from the answer table, not from the
scored paths. It is a second accounting pass, not independent new physics.
Unlike [AT04a](../codex-031-atlas/README.md#at04a--instruction-contrasts-and-underspecified-requests),
this is a **mid-execution** update. It tests both possible intentions for each
ambiguous observation instead of assigning a single arbitrary hidden label.

To run your own supervisor, first [build a verified Tree-40 RGB archive](../codex-136-rua-interactive-tree/README.md#2-run-an-external-planner).
Keep this archive and the evaluator away from the model. Use a new directory.

```sh
python -B -I "$D/benchmark275.py" run tree40.zip trial \
  --worker python -B -I -S -u "$D/worker275.py"
python -B -I "$D/benchmark275.py" score trial/answers.json independent.json
```

Replace the command after `--worker` with a **trusted, stateless, deterministic**
worker. A child process is not a security boundary. `worker275.py` implements
one JSON line in and out, including request identity. Replace `decide` to
consume the visible dialogue and two raw 256×256 HWC RGB frames (front,
wrist). Do not use input order or previous requests as hints. Answer with one
allowed token from the current prompt. An illegal word becomes `INVALID`;
wrong IDs, missing or repeated records and transport errors abort. Never
reissue an unresolved request. The optional `--timeout` before `--worker`
limits a round trip, not the physical task. A transcript alone cannot prove
which checkpoint generated it.

The example is a **template control**, not a model. It reads the update and
opening, ignores the pixels, and always reports `DONE`. On the fixed 8B
pickups it reaches 8/8 on each development column and 20/32 on each transfer
column. It does not prove general language or visual understanding.

## Protocol and denominators

1. The [historical 8B pickup](../codex-131-rua-living-hybrid/README.md) and
   its two-view outcome at tick 140 are shared, including pickup mistakes. An
   external participant does **not** choose the initial item in this test. Use
   [Tree-40](../codex-136-rua-interactive-tree/README.md) for that question.
2. **Clear** explicitly keeps or changes the original destination.
   **Ambiguous** withholds the intended destination. Both offer `PLATE`,
   `BASKET`, `ASK`. After `ASK` the user specifies the destination and the
   agent chooses between two actions. **Supplied** gives the same clarification
   before the choice. The user never executes the action. A guess never reveals
   the private destination, even at the final report.
3. The two hidden intentions give byte-identical observations until the user
   answers. The same input is asked only once, including across columns. A
   guess therefore matches one of two destinations but never both. A correct
   `ASK` uses the same continuation as the corresponding supplied condition;
   a tie there is by construction, not an independent confirmation.
4. After placement, normal and blocked releases share the same earlier choice.
   At tick 240 the supervisor can directly reopen then delegate withdrawal
   (`RETRY`) or delegate withdrawal alone (`RETRACT`). Both end at 280. `ASK`
   costs a conversation turn, not extra physical ticks. Physical outcomes
   come from [the measured bank](../codex-135-rua-physical-action-tree/README.md)
   under the **final user goal**, not the chosen tool or `DONE`. An invalid
   motion leaves the outcome unknown. An invalid report cannot undo a movement.
5. The 32 transfer conditions are eight layout–object starts × keep/change ×
   normal/blocked, on four layouts of one scene graph. Count a single ambiguous
   opportunity and two clear opportunities per start. `selective` requires an
   inquiry on ambiguity and legal direct choices on **both** clear updates;
   placement correctness is separate. Report verified successes per scheduled
   condition first. Report fully observed pairs and conditional 20-tick hold
   windows separately. Do not pool the three columns, confuse independent starts
   with repeated placements, or add development to transfer.

`usage.actual` counts distinct calls. `projections` describe which calls a
column references; neither waits nor inputs in those columns are additive.
Model time overlaps host waiting, which includes initial loading. No caller
waits for a real human in this test. This is not an online rollout, free-text
planning, a deployment clock, or an evaluation of a physical robot.
