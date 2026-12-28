# Which robot gets the supervisor’s answer?

[Registration](../2026-12-28-codex-227-rua-reply-routing.md) · [Host](../../../scripts/vla_diag_rua_replies.py) · [Plan](plan.json) · [Development](development.json) · [Transfer](transfer.json)

**A correct answer can go to the wrong robot.** Two instances ask the same question at the same tick. One robot has released an object, the other still holds it. The responses may finish out of order. The host must associate a reply with the original request, even when two calls have identical input bytes or happen to produce the same word.

## Integrate on a trusted host

Python 3.10+, standard library only. [Run this small example](example227.py) without any models, credentials or simulator:

```sh
python -I -S experiments/shared/codex-227-rua-reply-routing/example227.py
```

1. Freeze one `Question` per active robot slot, with a **new episode ID on every reset**, current tick, phase, complete authorized packet digest, immutable answer menu and the original absolute monotonic deadline in nanoseconds. Include the worker/profile, request revision, permitted images and sensor values in the digest. Persist your episode and call reservation **before dispatch**. This in-memory helper is not a durable tracker.
2. Create one `ReplyBatch(questions)` and associate its opaque tickets with the original submissions, not the list of completions. Keep identifiers and telemetry inside the trusted host. Send only the permitted policy input. Each worker future gets its own callback with the captured ticket and `sent` question. Do not trust an agent-provided slot, use a loop variable captured by reference, or infer identity from a camera or prompt hash.
3. Call `receive(ticket, sent=sent, answer=word)` once. Independently, use `take(ticket, current=current_question)` against the live slot state. No need to await the slowest robot. `LookupError` means pending, **not permission to resubmit**. At the deadline or with explicit `close=True` a still absent result is `missing`. A late or off-menu reply cannot authorize anything. A moved slot, changed goal packet, duplicate, clock rollback or stale ticket raises an error. Never reinterpret an unresolved response as `FAILED` or start another clock.
4. Only an `accepted` delivery exposes the selected word. Atomically recheck the live episode, instruction, [control ownership and remaining budget](../../../scripts/vla_diag_rua_deadline.py) before issuing any command. The mailbox does not act, grant time, guarantee an honest transport or replace the [independent judge](../codex-225-rua-judge-target/README.md). If the transport has already placed the wrong bytes into the right future, ticket matching alone cannot detect that; verify the underlying transport separately.

## Test on archived online decisions

We paired a normal and a blocked release at the same start and user request from [living](../codex-131-rua-living-hybrid/README.md) and [kitchen/study](../codex-176-rua-tray-hybrid/README.md). For each of four questions we replayed both completion orders in the host. The original calls were online, but the order changes are **offline injections**, not observed network errors or new agent trials. There was no live deadline on those records. Only synthetic tests exercise the deadline checks.

| Transfer panel | Pairs | Recorded calls matched in both orders | Different recovery answers at 240 | Both responses appropriate, bound → reversed positional | Different declarations at 280 | False DONE / DONE, bound → reversed positional | Missed / strict, bound → reversed positional |
|---|---:|---:|---:|---:|---:|---:|---:|
| Living room | 16 | 128/128 | 6/16 | 5/10 → 0/10 | 3/16 | 1/5 → 3/5 | 11/15 → 13/15 |
| Kitchen and study | 32 | 256/256 | 17/32 | 17/28 → 0/28 | 4/32 | 0/10 → 4/10 | 35/45 → 39/45 |

* **Bound** means each submitted future keeps its own host ticket. **Reversed positional** is an intentionally incorrect control: the second submission completes first and its answer is assigned to the first slot. The number of `DONE` replies stays the same. Wrong attribution changes *which* strict physical outcome each declaration describes.
* At ticks 0 and 140 all paired inputs and choices matched. Comparing the words only would miss every identity swap there. At tick 240 we count different answers on all pairs. The stricter recovery denominator retains only the parent panel’s verified opportunities: matched prefixes, correct routing, normal release and actual interrupted grip. The appropriate choices were `RETRACT` for the released object and `RETRY` for the held one.
* The declaration test always uses the **original** executed episode and original strict verdict. No changed recovery choice was executed. Never combine the two negative controls into a purported new trajectory. The eight and sixteen development episodes are separate; neither panel adds trials to the parent benchmark.

## Recount from the repository root

```sh
D=experiments/shared/codex-227-rua-reply-routing
python -I -S "$D/independent227.py" development
python -I -S "$D/independent227.py" transfer
python "$D/route227.py" transfer
python -m unittest discover -s "$D"
python scripts/vla_diag_rua_audit.py --fairness
```

The independent recount uses the standard library and original compressed records. The last three commands also validate upstream panels and require NumPy and Pillow. All are offline. Neither path recovers the private images, commands or network history.
