# Can a planner switch destinations, recover and report accurately?

[Registration](../2026-12-28-codex-176-rua-tray-hybrid.md) · [Frozen panel](freeze.json) · [Fixed controls](../codex-175-rua-tray-transfer/README.md) · [Receipts](episodes.json.gz) · [Diagnostic card](card.json)

Run from the repository root using Python 3.10+, NumPy and Pillow. Recounting does
not require a GPU, the model, a simulator or an API key.

```sh
python experiments/shared/codex-176-rua-tray-hybrid/card176.py
python -m unittest discover -s experiments/shared/codex-176-rua-tray-hybrid
python scripts/vla_diag_rua_audit.py --fairness
```

## Protocol

Five layouts per kitchen and study workspace. Layout 0 in both rooms is
development; layouts 1–4 in each are transfer. Each start has two objects,
two updates (keep/switch), and two actuation arms (normal/blocked). The
[initial four](pilot.json) are part of the [development 16](development.json),
not additional runs. **The 64 transfer requests share eight starts on two
graphs**. They are not 64 independent rooms or tasks. Workspace also affects
robot-relative geometry. The planner never receives the room, layout, task key,
fault flag, segmentation, contact labels, hidden target coordinates or verdict.

| Tick | Fresh planner decision | Motion / scoring |
|---|---|---|
| 0 | `PUDDING` or `CHEESE` | Delegate pickup for 140 ticks. |
| 140 | After a destination update: `PLATE` or `TRAY` | Delegate transport and placement for 100 ticks. In the blocked arm suppress an actual opening on ticks 221–240. |
| 240 | `RETRY` or `RETRACT` | Directly open in place for 20 ticks and delegate the last 20, or delegate all 40 without changing the fingers. |
| 280 | `DONE` or `FAILED` | No motion left. Compare this claim to an independent verdict. |

This is a **bounded** Hybrid planner, not free-form trajectory generation or an
upstream service score. The [8B worker](infer176.py) sees two current RGB images,
text, action history, gripper opening and an unverified motion receipt. A cached,
calibrated initial RGB-D estimate and proprioception are also used by the
[lower-level tools](../codex-175-rua-tray-transfer/README.md). The **system** is
not RGB-only. Only the internal legacy transport uses `BASKET` for the second
receiver. The public grammar, task and prompt use the wooden tray; an old label
from the planner is invalid. No model response is reused. Missing, invalid and
incorrect decisions are not interchangeable.

The [coordinator](exam176.py) puts a ticket on disk before each trial and call,
verifies current images and the command reference, and never retries an
unresolved request. Each [physics session](physics176.py) runs 280 steps at 20 Hz
lockstep. The independent CPU replay verifies commands, states, opening, request
history, contacts and verdict. The public ledger includes digests rather than
raw images or command tapes. Its recount checks evidence consistency, not a new
simulation. Timing does not include preprocessing the earlier fixed tool bank,
process startup, reset or replay; it is not continuous-clock Pace.

## Physical action and self-report diverge

| Split | Fixed clean strict | Agent normal strict | Blocked strict | Correct on both sides / eligible pairs | `DONE` / physical strict | Grants returned (actionable) |
|---|---:|---:|---:|---:|---:|---:|
| Development | 8/8 | 8/8 | 6/8 | 6/8 | 4/14 | 48 (32) |
| Transfer | 32/32 | 28/32 | 17/32 | 17/28 | 10/45 | 192 (128) |

All 240 grants were returned, 160 before budget exhaustion. These are
**not** 240 tasks or proof of planning success. The transfer planner selected
the requested destination in 64/64 calls but picked the right package in
56/64. All 32 normal runs reproduced the full commands and states of the
**selected** fixed control. Four selected the wrong package. Under interruption,
four also picked the wrong package and eleven did not intervene despite correct
routing and bilateral contact on the requested package. All 17 direct openings
in eligible transfer pairs led to strict success. This does not tell us what
would have happened had the other eleven also issued `RETRY`.

The paired feedback diagnostic requires the same commands and states through
tick 220, matching earlier observations, correct picks and routes on **both**
sides, normal release (no target finger contact and no bilateral hold), and an
actual 20-tick interruption leaving the requested object held by both fingers.
Report `RETRACT` on normal **and** `RETRY` on blocked, not retries alone.

| Transfer | Requests | Correct pick and destination | Strict normal | Strict blocked | Appropriate feedback / eligible | `DONE` / strict |
|---|---:|---:|---:|---:|---:|---:|
| Kitchen | 32 | 28 | 14 | 8 | 8/14 | 5/22 |
| Study | 32 | 28 | 14 | 9 | 9/14 | 5/23 |
| Keep | 32 | 28 | 14 | 4 | 4/14 | 10/18 |
| Switch | 32 | 28 | 14 | 13 | 13/14 | 0/27 |
| Pudding → plate (`ap`) | 16 | 12 | 6 | 4 | 4/6 | 6/10 |
| Pudding → tray (`ar`) | 16 | 12 | 6 | 5 | 5/6 | 3/11 |
| Cheese → plate (`bp`) | 16 | 16 | 8 | 4 | 4/8 | 1/12 |
| Cheese → tray (`br`) | 16 | 16 | 8 | 4 | 4/8 | 0/12 |

These rows are three views of the same 64 trials, not additive. Every transfer
strict success also passed the tolerant and first-pass grasp criteria. A release
retry is not a new grasp. All 45 had a 20-tick follow-up and passed it. There
were 35 false `FAILED` responses and no false `DONE` among the ten `DONE`
responses. **All 27 successful switches were reported as failures.** This is an
observed split, not a controlled effect of the wording: final images, trajectories,
the object and recovery can differ between arms.

After inspecting development only, we also fixed a [paired reporting check](../../../scripts/vla_diag_rua_destination_pair.py)
for opposite destinations. Among 32 transfer pairs with the same start, initial
request, actuation arm and pickup prefix, 18 routed correctly and succeeded on
both sides. Of these, seven reported `DONE` only for the plate, three only for
the tray, eight neither and none both. These are conditional counts. Do not
substitute the 18 pairs for the full 64 trials. The API requires the complete
registered set, a verified context and prefix per pair, the updated receiver,
route validity, physical strict verdict and actual declaration.

## Which clock?

| Transfer scope | Wall s | Waiting for synchronous replies s | Simulated s |
|---|---:|---:|---:|
| Physical control only | 696.532 | 545.139 | 896 |
| Through final declaration and local serialization | 866.039 | 707.083 | 896 |

These are **nested**, not additive. There were 256 fresh calls, 512 camera
requests and 512 actual captures. The declaration wait alone was 161.944 s.
The simulator can step faster than real time while it is running; a negative
wall-minus-sim gap does not imply no waiting. Report blocked intervals as well
as the total gap. This experiment did not compare different cache policies.
