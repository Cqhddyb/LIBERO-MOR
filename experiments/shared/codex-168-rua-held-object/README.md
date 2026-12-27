# Can the agent act on the package it identifies?

[Registration](../2026-12-28-codex-168-rua-held-object.md) · [Inputs](inputs.json) · [Pilot](pilot.json) · [Remaining receipts](rest.json.gz) · [Results](card.json) · [Worker CLI](../../../scripts/vla_diag_rua_held.py)

In the [process card](../codex-167-rua-process-card/README.md) a text and
aperture rule can answer every changed-goal question. Here **the same text
requires opposite answers** depending on the observed package. The worker
sees front and wrist RGB and a question. It does not see the opening, tool
history, route, task ID, true object or outcome. No answers carry over to
later questions.

For each supplied grasp, ask which package is held, in both answer orders.
Separately ask it to place a named package here, but lift away with the
fingers closed if the other package is held. Cross two package names with
two action orders. Both physical alternatives are already verified on the
[living table](../codex-163-rua-living-intent/README.md) and the
[main table](../codex-118-rua-release-or-retain/README.md).
The rule is about the **held object**, not the [predicted receiver](../codex-123-rua-visual-switch/README.md).

## Results: correct answers and successful reversals

Match two held objects at the same layout and receiver. `Both images` means
that for one exact text and option order, **both grasps** got the right
answer, not that the two cameras voted the same way. `Both requests` changes
the requested package at a fixed grasp and order. Each main-table layout is
kept: only four of the six main-table states form complete pairs. Unpaired
states count for the individual questions but not for a two-grasp comparison.

| Panel and worker | Identify | Both images: identify | Choose action | Both images: action | Both requests: action |
|---|---:|---:|---:|---:|---:|
| Living transfer · 2B | 24/32 | 8/16 | 33/64 | 2/32 | 1/32 |
| Living transfer · 8B | 18/32 | 2/16 | 31/64 | 0/32 | 0/32 |
| Main · 2B | 12/12 | 4/4 | 10/24 | 0/8 | 0/12 |
| Main · 8B | 9/12 | 3/4 | 12/24 | 0/8 | 0/12 |
| Living development · 2B | 5/8 | 1/4 | 8/16 | 0/8 | 0/8 |
| Living development · 8B | 4/8 | 0/4 | 9/16 | 2/8 | 1/8 |

**On the main table the 2B worker answered all 12 identification questions
correctly, yet never chose correctly for both images at one fixed action
prompt.** This is a behavioral contrast between two probes, not evidence of
where in a network the error arose. Both workers gave legal letters on every
question. In the eight transfer pairs the 2B worker passed all four naming
questions for two pairs, the 8B worker for none. Neither passed all eight
action questions on any pair. Consequently the full conjunction is 0/8 for
both. The four layouts are related, not 64 independent trials.

### Did the images matter?

Each worker answered the six unique prompts once with identical gray views.
These six choices are reused, not extra calls. On the balanced transfer set
both workers got 16/32 naming and 32/64 action questions correct with gray
images. No deterministic text-only answer can pass a matched `both images`
comparison. That does not imply chance performance is the only possible
failure mode. Compared with gray, real images changed which questions were
right, even where the total hardly moved:

| Gray → RGB on living transfer | Naming gained / lost | Actions gained / lost |
|---|---:|---:|
| 2B | 11 / 3 | 12 / 11 |
| 8B | 2 / 0 | 9 / 10 |

The 26 states produce 156 distinct RGB questions plus the six gray ones,
**162 new calls per model**, including 12 on the first development pair.
Qwen3-VL-Instruct workers ran CPU BF16, greedy SDPA, 32 new tokens maximum,
without demonstrations. They had 38,232 input tokens each across the same
packets. These are decisions on supplied states, not proof of autonomous
routing, visual semantics, real-time behavior, model-size effects or new
physics. A useful cue could be a pose, color, background or relative motion
of the cameras rather than a representation of object identity. The
[separate labelled-example control](../codex-169-rua-object-prototypes/README.md)
checks whether image differences can be used at all, not whether either
planner uses them.

For action errors conditional on stable identification, see the
[same-worker decomposition](../codex-170-rua-name-to-action/README.md).
It needs no new answers.

## Verify and connect a new worker

Python 3.10+, NumPy and Pillow. The first three commands require no images,
network, simulator, or checkpoints:

```sh
D=experiments/shared/codex-168-rua-held-object
CLI=scripts/vla_diag_rua_held.py
python "$D/card168.py"
python -m unittest discover -s "$D"
python "$CLI" self-check
```

For real packets generate both the [living archive](../codex-139-rua-clean-rebuild/README.md)
and [main-table packets](../codex-122-rua-rebuild-interface/README.md).
Set `ZIP` to the private `tree40.zip`, `PACKETS` to the main builder's
`$OUT/packets` folder and `WORK` to a private directory. The default
[first-letter example](../codex-164-rua-intent-format/example164.py) answers
`A` to every question on this panel. The image-bound run reproduced the
constant control byte-for-byte, including zero successful visual reversals.

```sh
python "$D/card168.py" --images "$ZIP" "$PACKETS"
EXAMPLE=experiments/shared/codex-164-rua-intent-format/example164.py
python "$CLI" run "$ZIP" "$PACKETS" "$WORK/held" --worker python -I -u "$EXAMPLE"
python "$CLI" verify "$ZIP" "$PACKETS" "$WORK/held"
python "$CLI" score "$WORK/held/answers.json" "$WORK/independent.json"
```

Adapt only `decide` in a copy of the example. Use a deterministic stateless
JSONL worker, isolated from the evaluator and stored answers. Each request
contains `text` and a base64 `rgb` pair (front then wrist, 256×256×3 each).
Return the visible packet hash as `question` and a single `answer`. Only A
or B after trim and uppercase are legal. `INVALID` counts against scheduled
accuracy, not as an executed action. A missing answer is not an abstention.
`verify` checks the supplied image bytes; `score` alone does not authenticate
a session. Never submit a pending request twice.
