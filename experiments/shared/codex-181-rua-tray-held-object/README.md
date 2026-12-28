# Can a planner use the object it recognizes to choose the action?

[Registration](../2026-12-28-codex-181-rua-tray-held-object.md) · [Physical forks](../codex-180-rua-tray-opposite-intents/README.md) · [Questions](inputs.json) · [First pair](pilot.json) · [Remaining calls](rest.json.gz) · [Card](card.json) · [CLI](../../../scripts/vla_diag_rua_held.py)

**The 2B model identified the held package on 55 of 56 transfer questions. Neither model answered both conditional requests correctly on any of the 56 matched checks.** Those are different tests. A correct label does not demonstrate that the planner will apply a conditional instruction. This is a comparison of prompted decisions, not a mechanistic explanation or a new robot success rate.

## What must change?

The benchmark supplies front and wrist RGB at tick 240. Each question stands alone, with no gripper reading, tool history, preceding answer or intended destination. The two possible actions use the remaining 40 ticks: open in place then retreat, or retreat closed. Both motions have been independently checked for placement and for holding the requested object at least 20 mm higher for all ten final ticks. The correct action flips in either of these tests:

- **Change the package in hand** at the same room, layout and receiver, keeping the question and button order unchanged. One example: place the pudding here, but hold and lift the other package. Both grasps must receive the right action. The images can differ beyond the package itself; this is not a pixel-isolated intervention.
- **Change the named package** at the same grasp, with identical images and action order. One request now requires placing the object; the other requires keeping it. Both decisions must be right. Separately, reverse the action order without changing the request.

These are the [same six questions per state as before](../codex-168-rua-held-object/README.md), on two new workspaces. The [upstream agent](../codex-176-rua-tray-hybrid/README.md) reached the requested blocked hold in 8/8 development and 28/32 transfer requests. Four earlier routing errors remain excluded from the decision questions, not converted into easier goals. Each transfer room has 14 supplied holds: six complete package pairs and two unpaired holds. The latter still count in individual and same-image comparisons. The 28 holds share eight starts, not 28 independent layouts. This evaluation is conditional on the upstream 8B agent's routing, not a comparison of which states the two models could have reached unaided.

## Decisions, not episodes

| Worker and split | Identify | Both images: identify | Action | Both images: action | Both requests, same image | Both orders: action |
|---|---:|---:|---:|---:|---:|---:|
| 2B kitchen development | 8/8 | 4/4 | 8/16 | 0/8 | 0/8 | 4/8 |
| 2B study development | 8/8 | 4/4 | 6/16 | 1/8 | 0/8 | 1/8 |
| 8B kitchen development | 6/8 | 2/4 | 7/16 | 0/8 | 0/8 | 3/8 |
| 8B study development | 7/8 | 3/4 | 7/16 | 0/8 | 0/8 | 3/8 |
| 2B kitchen transfer | 27/28 | 11/12 | 25/56 | 0/24 | 0/28 | 10/28 |
| 2B study transfer | 28/28 | 12/12 | 24/56 | 0/24 | 0/28 | 4/28 |
| **2B transfer total** | **55/56** | **23/24** | **49/112** | **0/48** | **0/56** | **14/56** |
| 8B kitchen transfer | 21/28 | 7/12 | 25/56 | 2/24 | 0/28 | 9/28 |
| 8B study transfer | 26/28 | 10/12 | 23/56 | 0/24 | 0/28 | 8/28 |
| **8B transfer total** | **47/56** | **17/24** | **48/112** | **2/48** | **0/56** | **17/56** |

Transfer totals do not add observations or pair across rooms. The two Qwen3-VL workers returned legal letters on **all 432 new questions**. On transfer, both naming orders succeeded at 27/28 and 19/28 holds respectively. All four naming decisions passed on 11/12 and 5/12 complete pairs. Neither passed all eight action decisions on any pair (joint identification and action: also 0/12). A fixed first button gets 56/112 action questions right but passes neither reversal test.

Each model also has six identical, previously answered gray controls. [The host](exam181.py) verifies the corresponding worker profile, synthetic checks, prompt and exact packet bytes before reusing a reply. No gray calls were repeated. Gray-to-RGB changes on transfer:

| Worker | Gray identify | Gained / lost with images | Gray action | Gained / lost with images |
|---|---:|---:|---:|---:|
| 2B | 32/56 | 24 / 1 | 56/112 | 14 / 21 |
| 8B | 28/56 | 19 / 0 | 56/112 | 3 / 11 |

Four unpaired holds mean the naming distribution need not be balanced. Gray inputs cannot solve either side of a *pair jointly* when identical text requires opposite answers. Results depend on the exact prompt, response interface and supplied histories. They do not establish blindness, an architecture limitation, training coverage or deployment speed.

## Recount or connect a new worker

Python 3.10+, NumPy and Pillow. Use a fresh output path. These commands need no images, simulator, model or API key:

```sh
D=experiments/shared/codex-181-rua-tray-held-object
CLI=scripts/vla_diag_rua_held.py
python "$D/card181.py" --export tray-answers
python "$CLI" --tray score tray-answers/2b.json tray-2b.json
python "$CLI" --tray score tray-answers/8b.json tray-8b.json
python "$CLI" --tray self-check
python -m unittest discover -s "$D"
```

[Generate the directory from standard assets](../codex-183-rua-tray-rebuild/README.md) without the original agent or private images. With a private evaluator directory `PACKETS` containing the 36 original step-240 `NN.bin` packets (two-digit **source index**, not slot), use:

```sh
python "$D/card181.py" --packets "$PACKETS"
python "$CLI" --tray run "$PACKETS" tray-run --worker python -I -u experiments/shared/codex-164-rua-intent-format/example164.py
python "$CLI" --tray verify "$PACKETS" tray-run
```

The example always chooses A and is not a model. A new worker must answer **its own 222 distinct questions**, including its six gray controls. The public JSONL input is only `text` plus base64 `rgb` (front, then wrist, each 256×256×3); answer with `question` and `answer`. The [example](../codex-164-rua-intent-format/example164.py) computes the question digest. `score` checks the answer set, not image provenance. `verify` also binds the inputs to the camera bytes. Only run trusted commands, keep packets and labels away from the worker, and do not resend pending requests.
