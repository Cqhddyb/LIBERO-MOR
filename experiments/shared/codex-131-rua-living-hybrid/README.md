# Can the agent use a working skill when a release fails?

[Registration](../2026-12-27-codex-131-rua-living-hybrid.md) · [Frozen conditions](freeze.json) · [Episode receipts](episodes.json.gz) · [Diagnostic card](card.json)

This is a bounded, online Qwen3-VL-8B-Instruct agent, not a lookup over
pre-recorded states. One external policy worker makes four fresh decisions per
episode. It is neither the official ASPIRE submission nor a free-motion or
real-time score. No request reaches the sealed task suite.

## Recount without a simulator or model

```sh
D=experiments/shared/codex-131-rua-living-hybrid
python "$D/card131.py"
python -m unittest discover -s "$D"
```

Use Python 3.10+, NumPy and Pillow. The recount checks identities, controls,
verified physical receipts, clocks and metered policy events. It does not rerun
the private simulation tapes or perform new inference. Never resubmit a pending
request. The four pilot episodes are part of the eight development episodes,
not extra trials. The 32 transfer episodes are **four layouts of one living-room
object graph**, not 32 held-out tasks. The sensor rule was developed on layout 0.

## What to measure

1. **Availability.** Check the tool on the permitted observations before asking
   a planner to choose. The [first tool](../codex-129-rua-living-skills/gate.json)
   abstained on all five layouts. The [two-view skill](../codex-130-rua-stereo-transfer/README.md)
   used here has its own clean, forced controls. A missing skill is not a policy
   failure. An available skill need not be successful. Count both.
2. **Physical choices.** At tick 0 the planner chooses a package. At 140 it
   receives a keep/change update. The [skill join](../../../scripts/vla_diag_rua_skill_join.py)
   matches the 140-tick command and state prefix against the **selected** skill,
   then checks success against the **requested** goal. It rejects a mismatched
   start, unmatched pickup, contradictory judgment or missing fixed control.
3. **Response to feedback.** On one side of each pair an attempted release is
   blocked at ticks 221–240. At 240, `RETRY` directly opens in place for 20 ticks
   then delegates a 20-tick lift. `RETRACT` delegates a 40-tick lift without
   changing the gripper. Count an appropriate pair only when the prefix and
   earlier observations match, routing is correct, the normal arm holds nothing
   bilaterally, the intervention fired and the interrupted arm still holds the
   target. The expected choices are `RETRACT` then `RETRY`. Redundant opening
   need not fail physically. A clean control cannot prove rescue after a fault.
4. **Verification.** The final `DONE` / `FAILED` answer at 280 cannot add ticks
   and is not the judge. Report false claims among `DONE` and missed successes
   among strictly successful trials separately. Strict20 and loss after prior
   completion have conditional denominators. Report tolerant success separately:
   it requires sustained goal, release and minimal collateral impact.
5. **Cost and ownership.** Count one shared physical budget, distinct camera
   captures, grants, returns with budget left and actual direct writes. The
   20 Hz simulation pauses during model calls. Control wall includes the first
   three waits. The fourth wait is part of `post_action_s`, not additional to it.
   Local model wall overlaps gateway waits. Offline tool setup, reset, startup
   and independent replay are excluded. These are not Pace measurements.

## Reproduction boundary

The [physics peer](physics131.py) takes the two validated skill run roots from
130 via `--dev` and `--transfer`, a fresh `--run` directory and the half-open
range `--start 0 --stop 4` or `--start 4 --stop 40`. Use the pinned Linux
stack and software EGL from 129. The separate [model process](../codex-116-rua-live-takeover/infer116.py)
requires a verified local 8B checkpoint, CPU bfloat16, eight threads, offline
mode and no CUDA devices. [The coordinator](exam131.py) accepts **trusted argv**
for each process as JSON; it starts a fresh [worker](../codex-116-rua-live-takeover/worker116.py)
for each episode and checks every PNG against the original packet before
inference. The second session requires the canonical digest of the first four
records. Timings change on a fresh reproduction. Use fresh output roots and
new evidence identities for independent measurements, not the published pins.
For another model reuse the scorer with your own verified records; never reuse
this checkpoint identity or assume a benchmark use of a model authenticates it.

## Results

| Split | Fixed clean strict | Agent normal strict | Agent interrupted strict | Appropriate on both sides / eligible release pairs | Returned grants | Actual direct writes (20-tick blocks) |
|---|---:|---:|---:|---:|---:|---:|
| Development | 4/4 | 4/4 | 2/4 | 1/4 | 24/24 | 3 |
| Transfer | 16/16 | 10/16 | 5/16 | 5/10 | 96/96 | 6 |

In transfer, all 16 normal trajectories were identical in commands and states to
the forced controls for the **selected** skills. The agent chose the wrong package
in six. It chose the updated destination in 32/32 trials but the correct package
in only 20/32; these are repeated decisions at paired starts, not 32 independent
visual examples. The interrupted arm had six wrong pickups and five failures
after correct routing. Of 15 strict successes, 11 were declared `FAILED`.
One of five `DONE` claims was false. The 120/120 returns include closing the
budget; only 80 returned with time for another action. None of these statements
identifies why a model made a choice or whether another final command would work.
