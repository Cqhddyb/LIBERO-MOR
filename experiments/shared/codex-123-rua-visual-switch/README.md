# Would opening here put the package in the right place?

[Registration](../2026-12-27-codex-123-rua-visual-switch.md) · [Frozen inputs](inputs.json) · [Recount](card123.py) · [Card](card.json)

The [earlier instruction test](../codex-122-rua-rebuild-interface/README.md)
was solvable from text alone. Here the request specifies a destination, not
whether to open the gripper. With **exactly the same words**, the correct
choice must reverse when the image pair changes. A controller should release
only if the package would go to the requested receiver; otherwise it should
lift the package away without opening.

## What is matched?

The six held states form three pairs, each with the same initial layout and
package. In each pair, opening at one handover led to the plate and at the
other led to the basket. Both choices are real, already verified actions:
[116/117](../codex-117-rua-takeover-rescue/README.md) provide the motion and
endpoint evidence and [118](../codex-118-rua-release-or-retain/README.md)
checks retention. All six open branches passed strict placement and direct
support for exactly the designated receiver. All six alternative branches
retained and lifted the package. This is not a test of getting into these
states autonomously. Different views may also reveal arm pose or background
cues; the test cannot isolate visual features.

Each pair crosses the two physical endings, two requested destinations and
two button orders. Each of four prompts occurs with all six image pairs.
Only `text` and the two RGB images cross the inference boundary. No task ID,
opening measurement, note, previous tool call or goal truth is sent on the
main track. Each of 48 distinct requests per planner is answered once, in
request digest order, without conversation history:

| Track | Unique calls | Interpretation |
|---|---:|---|
| Conditional action | 24 | Require correct image, instruction and option reversals separately. |
| Predict the receiver | 12 | Name the landing site in both orders; no action choice. |
| Blank views | 4 | Constant grey frames for the four main prompts. Each choice is reused six times **only** for matched comparisons. |
| Privileged preview | 8 | Grey frames plus the independently verified landing site. Not RGB-only, not a leaderboard score. |

## Results

| Planner | Valid main | Main correct | Correct on both images at fixed text | Both requests at fixed images | Both button orders | Receiver | Privileged preview |
|---|---:|---:|---:|---:|---:|---:|---:|
| [Qwen3-VL-2B](2b.json) | 0/24 | 0/24 | 0/12 | 0/12 | 0/12 | 0/12 | 0/8 |
| [Qwen3-VL-8B](8b.json) | 24/24 | 12/24 | 0/12 | 0/12 | 6/12 | 7/12 | 6/8 |

The 8B model used **12 A and 12 B** but chose **keep holding on all 24**.
All 24 choices matched the corresponding four blank-view answers. It got
both receiver orders right in 3/6 states and both preview orders in 2/4
conditions. These observations do not establish that the model never uses
vision or that a specific training or architectural choice caused the result.

The 2B model produced no exact A/B answer on any track. All 24 main
responses used the full 12-token allowance. The receiver responses used seven
tokens, so the limit alone cannot explain every invalid output. Invalid
answers fail the interface; **accuracy given a valid response is undefined**,
not evidence of zero perception. Do not repair invalid outputs after the fact.
Neither planner passed all eight questions in any of the three groups.
These are 96 new one-step calls, zero new autonomous trials, two layouts on
one tabletop. CPU host times are not a speed comparison.

## Recount and plug in a selector

From the repository root, Python 3.10+ with NumPy and Pillow:

```sh
D=experiments/shared/codex-123-rua-visual-switch
python "$D/card123.py"
python -m unittest discover -s "$D"
```

To run a new selector, first [rebuild the six handovers](../codex-122-rua-rebuild-interface/README.md).
Use that `OUT` directory. No historical packet files are needed. Example:

```sh
D=experiments/shared/codex-123-rua-visual-switch
B=experiments/shared/codex-122-rua-rebuild-interface
python "$D/panel123.py" --packets "$OUT/packets" --export "$OUT/switch.jsonl"
python "$B/agent122.py" first "$OUT/switch.jsonl" "$OUT/answers.jsonl"
python "$D/card123.py" --answers "$OUT/answers.jsonl"
```

Replace `first` with your own isolated selector using the same `question`
(input-line SHA-256) and `answer` schema. Require one independent answer per
input; no row index, hash lookup, shared memory, roster or cross-track access.
This public development panel is not a hidden test. The two offline reference
policies use [infer123.py](infer123.py), greedy BF16 decoding with SDPA, eight
CPU threads and up to 12 new tokens. [exam123.py](exam123.py) checks the
snapshot, duplicate warmup probes and first four decisions before continuation.

To score only your own complete physical reversal groups, run
`python -m scripts.vla_diag_rua_visual decisions.json` on an array with keys
`group` (string), `landing` and `want` (`plate` or `basket`), `first` (action
assigned to A: `open` or `keep`), and `button` (`A`, `B`, `INVALID`). Include
all eight cells per group. This compact scorer trusts the caller's landing
labels; only the full recount binds these labels to the archived motion proofs.
