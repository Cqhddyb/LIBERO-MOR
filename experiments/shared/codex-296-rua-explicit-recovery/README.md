# At hand-back, should the supervisor retry or leave the object alone?

[Registration](../2026-12-30-codex-296-rua-explicit-recovery.md) · [Connect your own simulator / 中文](portable.md) · [Kit digest](archive.json) · [Question and branch inventory](panel.json) · [Scripted controls](controls.json)

**Following the words alone is enough for 280 witnessed finishes on 584 hand-backs. It is not enough to handle both first placements of even one instruction.** With the same four physical options, only 107 of the 292 instructions have a witnessed solution for both placements at all. Keep the full 292 and publish this constraint alongside the score. Do not attribute the other 185 misses to a supervisor.

The [earlier supervisor](../codex-295-rua-report-to-repair/README.md) could only *report* an error. Here the participant chooses an executable tool. A single reply specifies two commands: wait or retry the first delivery in the opposite direction, then route the second object to the tray or basket. The user goal is used to write the instruction and judge the result, never to route a chosen tool. Changing the first assignment changes which physical trajectory implements a reply.

## Two different uses

1. **New simulator.** [Run a decision process and two real callbacks](portable.md) with your own simulator. The small kit exercises the complete path with artificial evidence. Each requested and applied action is compared as seven float32 values, and the two returns must occur at ticks 560 and 840. The independent evaluator checks measured relative motion on the same ticks as bilateral contact. No archive is required. The bundled worker and simulator are synthetic.
2. **Archived physical controls.** The [four actions](../codex-293-rua-split-repair/README.md) were individually measured under the same 42-second budget. We can check which answers are feasible without making a model call. An answer later matched against those measurements is **not** an additional rollout. No new model responses are included in the controls below.

## What the tools permit on the transfer set

| Rule or feasibility check | Single witnessed finishes / 584 | Same instruction, both placements / 292 | Both instructions, both placements / 146 |
|---|---:|---:|---:|
| Always wait; send the second object where the instruction says | 280 | 0 | 0 |
| Privileged state: flip only confirmed misdeliveries, follow the second instruction | 393 | 107 | 20 |
| At least one of the four branches has the required witness | 393 | 107 | 20 |
| At least one branch reaches strict, regardless of witness | 394 | 107 | 20 |
| At least one branch meets the separate low-impact condition | 392 | 106 | 20 |

The first two rules are scripted checks, **not learned agents**. The privileged rule uses just the first object's physical status, not any future endpoint. We simulated its decisions by indexing measured branches. It has no access to that status in the reset-image control and then waits. The last three rows use outcome information and are feasibility counts, not policies or claims that a different skill could not succeed. The development panel is separate: only 3/8 instructions have witnessed solutions on both placements, versus 6/8 with strict alone.

**Why two denominators?** Score the two choices separately from execution. The privileged rule specifies both correct decisions on 582/584 references (two hand-backs unresolved), yet only 393 have a demonstrated physical finish. A missing result is not evidence of a perception error. Conversely, an absolute destination guessed from the text can earn an endpoint without showing feedback use. Keep the same-instruction paired score, the initial state, the two decision components and the endpoint together.

### Question and option controls

Four cyclic rotations put each action in every letter position. The first assignment is hidden in the question. With reset views, both outcomes of the same instruction have exactly the same text and pixels, so they share a single answer. The hand-back view is captured after 280 ticks. Opposite intents have different reset receipts even though the pixels match. Each worker would receive 96 unique development requests (128 references) and 3,504 transfer requests (4,672 references), checked for overlap with previous orders. These are **planned inputs**, not completed calls. A single instruction is not eight new tasks because it was presented with four menus and two observation times.

```sh
D=experiments/shared/codex-296-rua-explicit-recovery
python -B -I -S "$D/bundle296.py" RUA-Recovery-Host-296.zip
python -B -I -S "$D/exam296.py" preflight
python -B -I -S "$D/score296.py" controls
python -B -I -S -m unittest discover -s "$D"
```

The last three commands use the repository. A second reader checks the physical ceiling from the individual final-window tick strings, not a sum of success rates. No simulator, camera files or GPU are required for these checks.
