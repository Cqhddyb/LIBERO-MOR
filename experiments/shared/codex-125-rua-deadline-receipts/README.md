# One wall budget, one command admission

[Registration](../2026-12-27-codex-125-rua-deadline-receipts.md) · [Host](../../../scripts/vla_diag_rua_deadline.py) · [Evidence](evidence.json) · [Card](card.json)

A lost delivery receipt is not evidence that the robot has stayed still.
A hand-back is not permission to keep acting after the deadline. This is
an optional host wrapper, **not** a change to any past evaluation.

## Use in a trusted evaluator

```python
from scripts.vla_diag_rua_deadline import CommandWindow

# Create before the first observation request. The evaluator owns the budget,
# sensor profile, callbacks, ticket and identity of the allowed worker.
host = CommandWindow(instruction, initial_proprio, simulator_step,
                     budget=280, wall_ns=30_000_000_000, frames=public_frames)
rgb = host.read('agentview', frame=host.tick, profile='public')
ticket = host.issue('skill', 20, frame=host.tick)  # or 'direct'
# Send only permitted inputs. Use a separate IPC timeout; no host objects.
block = request_twenty_commands(rgb)
receipt = host.submit(ticket, block)  # exactly one evaluator-side dispatch
recovered = host.status(ticket)       # same record, no physical side effects
```

Use one instance per episode. Each call takes **1–20** seven-channel
normalized OSC commands; the entire block must validate before the first
step. `issue()` chooses the required length. The host controls sequencing;
do not let the worker select its own role. Resolve a lost acknowledgement
with `status`, never by resubmission. `waiting` means no dispatch has been
observed, not permission to send a duplicate. If a reply never arrives,
the host must explicitly `abandon(ticket)` to close the pending request.
Busy calls fail fast; poll only the read-only endpoint after the operation.
There is no cross-process or post-crash durable ledger. `unknown` is not zero
motion and must not be charged to policy failure. Keep confirmed ticks,
possible unconfirmed execution and physical outcomes separate.

The production default is a single monotonic clock, not one timer per
worker, camera or grant. The deadline is an **admission** limit, not thread
preemption: an admitted simulation step may return after expiry. Recheck
before the next tick. `availability()` distinguishes physical steps remaining
from wall time and permission to submit. `grants[].physical_can_act` only
characterizes the underlying physical host at hand-back. The caller still
needs to enforce process lifetimes and external service limits. Neither
inference nor waiting advances simulated physics in this control.

## CPU experiment

The clock here is **controlled**, not elapsed real time. At each step the
fixture advances it one unit. MuJoCo runs on the same Atlas scene and start
for all eight control branches. The 20 commanded ticks do not include reset.
No policy, service, real network failure, rendering, simulated pacing or
success-rate measurement is involved.

| Controlled event | Direct ticks | Delegated ticks | What was checked |
|---|---:|---:|---|
| Normal | 20 | 20 | Full block; caller receives completion. |
| Drop the acknowledgement | 20 | 20 | Discard the response, look it up and reject the attempted duplicate. |
| Reply at the deadline | 0 | 0 | No motion; same initial and final state. |
| Deadline after seven ticks | 7 | 7 | No eighth tick. The grant ends, but the 13 unused ticks cannot be spent. |

All 94 physical ticks matched the relevant 0-, 7- or 20-tick native prefix.
A separate CPU child for each length applied the commands directly (27 ticks
in total). We compared command bytes and every state, including the start.
[The pilot](pilot.json) is counted once. In the separate 20 synthetic cases,
two failing callbacks were entered but did not return: 182 callback entries,
180 confirmed ticks. For each failure the fourth tick was uncertain. These
counts are not a probability of faults in deployed systems.

## Recount or reproduce

```sh
D=experiments/shared/codex-125-rua-deadline-receipts
python "$D/card125.py"
python -m unittest discover -s "$D"
```

This reruns the synthetic checks and verifies the published prefix hashes,
expected statuses, counts and branch bindings, not the simulator. For a new
registered reproduction, use the [031 CPU stack and assets](../codex-031-atlas/README.md),
`CUDA_VISIBLE_DEVICES=''`, no renderer, and a fresh directory:

```sh
python "$D/run125.py" pilot new-output
# Inspect pilot.json; pass the printed SHA-256 of its canonical JSON without LF.
python "$D/run125.py" finish new-output --pilot-sha <verified-digest>
```

Never resume a partial attempt by overwriting a lock or replaying a command.
The evidence is not a speed comparison, outage simulator or proof of exactly-once
delivery on an unreliable network.
