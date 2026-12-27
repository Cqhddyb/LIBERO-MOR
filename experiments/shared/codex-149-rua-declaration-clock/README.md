# When does an agent episode end?

[Registration](../2026-12-28-codex-149-rua-declaration-clock.md) · [Declaration host](../../../scripts/vla_diag_rua_declaration.py) · [Episode clocks](clock.json) · [Original physical and reporting results](../codex-131-rua-living-hybrid/README.md)

Counting only the last action missed **at least 89.092 seconds** across the
32 transfer episodes of the Qwen3-VL-8B-Instruct agent. All 32 control
intervals were below the 14 seconds simulated per episode. Adding the final
camera and reporting phase took **21/32** to at least 14 seconds, including
six physical successes. This does **not** mean 21 live timeouts.

## What the older clocks can establish

Each earlier episode ran in lockstep, not against a live deadline. The
simulation clock ran at 20 Hz for 280 ticks. Four synchronous decisions were
made on CPU. The first three waits are part of the control interval. The
fourth is part of the separately recorded terminal interval, which also
includes observations and host work. There is an unmeasured gap between the
intervals. Their sum is a **lower bound**, not a complete observation-to-answer
stopwatch. Below the reference remains inconclusive.

| Split | Control < 14 s | Measured sum ≥ 14 s | Strict, all | Strict in rows crossing 14 s | Strict and DONE in crossing rows |
|---|---:|---:|---:|---:|---:|
| Development, normal | 4/4 | 2/4 | 4/4 | 2/2 | 1/2 |
| Development, blocked | 4/4 | 2/4 | 2/4 | 1/2 | 0/2 |
| Transfer, normal | 16/16 | 10/16 | 10/16 | 4/10 | 2/10 |
| Transfer, blocked | 16/16 | 11/16 | 5/16 | 2/11 | 0/11 |

In transfer, the measured segments total 365.655 s control + 89.092 s final
= 454.748 s before rounding. This includes 294.270 s and 85.451 s of blocking
respectively. Four waits alone never reached 14 s in any of the 40 records.
Do not add local inference durations or camera service time again. Of four
transfer episodes with both strict physical success and an agent DONE, two
were in the crossing set. A different live protocol could change decisions,
execution and the population reaching the final question. No labels were
changed. The [separate camera control](../codex-147-rua-camera-budget/README.md)
used a different workload; its savings cannot be subtracted from these rows.

```sh
D=experiments/shared/codex-149-rua-declaration-clock
python "$D/card149.py"
python -m unittest discover -s "$D"
```

This revalidates all 40 existing receipts, 160 real decision records and
both original split totals. The new API below is tested separately, not
retroactively applied to the archived runs.

## For a new live trial: one clock through the final reply

```python
from scripts.vla_diag_rua_declaration import DeclarationWindow

# Trusted side only. Choose the fixed profile, camera list and limit before reset.
host = DeclarationWindow(text, initial, step, frames=frames, budget=280,
                         wall_ns=14_000_000_000, profile='public',
                         cameras=('agentview', 'robot0_eye_in_hand'))
# Execute all control blocks using issue / submit; check acknowledgements.
# Only after the final physical tick is confirmed:
ticket, images = host.begin_declaration(frame=280)
if images is not None:
    # Pass only approved observations via the worker boundary. Enforce an
    # external IPC timeout; bind the reply to this request before accepting it.
    answer = ask_once(images)  # 'DONE', 'FAILED', invalid text, or None if lost
    host.finish_declaration(ticket, answer)
receipt = host.declaration_status(ticket)
```

The terminal bundle is all-or-nothing. Unlike `CommandWindow.read_final`,
this interface cannot issue individual reads on demand. A late sensor return
withholds all images; a reply reaching the cutoff or later is not accepted.
A missing reply is `not_received`, not FAILED. The ticket cannot restore
control, move the robot, make an extra declaration or certify task success.
A status lookup does not send a new question. Keep tickets out of the worker.

For a finished receipt the additive fields are `control_ns`, `sensor_ns`
(terminal capture only), `other_terminal_ns` and `reply_interval_ns`. The last
includes any time from bundle readiness until the evaluator registers the
answer, including IPC and formatting. They sum to `elapsed_ns`. Clock or
sensor errors are invalid measurements. The host cannot stop a hung callback
or provide durable delivery after a process crash. Use separate service limits,
an independent physical judge and a new host instance for each episode.
