# When the final question is identical, did the supervisor use this episode's reading?

[Registration](../2026-12-28-codex-204-rua-episode-memory.md) · [Host](../../../scripts/vla_diag_rua_memory.py) · [Example worker](worker204.py) · [Recorded pairs](plan.json) · [Card](card.json)

A current sensor can overwrite a stale value and hide a reset bug. Ask for a decision again **after reset with the last reading missing**. Keep the worker alive; restarting the process at every reset cannot test the boundary. This is an offline process diagnostic, not a real-time or physical score.

## Run your own worker (Python 3.10+, standard library)

From the repository root, use an unused directory for each planned attempt. This example is one continuous process, not the two-process calibration below.

```sh
D=experiments/shared/codex-204-rua-episode-memory
A=scripts/vla_diag_rua_memory.py
PIN=$(python "$A" freeze "$D/plan.json")
python "$A" run "$D/plan.json" --pin "$PIN" --out my-session --worker python "$D/worker204.py" updated
python "$A" score "$D/plan.json" --pin "$PIN" --transcript my-session/transcript.json
```

Keep the pin independently **before** dispatch. Replace the command after `--worker` with your own trusted process. The subprocess is not a sandbox. For a blind evaluation isolate the files and services of the worker from the host, roster and physical outcomes. An unresolved exchange leaves a reservation; investigate it rather than resending. `score` verifies the ordered ledger without calling the worker. A digest binds a receipt to bytes; it does not attest the worker's internal execution.

The host sends one compact JSON line at a time. All program output except the replies should go to stderr. Reply with a JSON line containing exactly `question` (lowercase SHA-256 of the received line excluding LF) and `answer`. The first three operations require `ACK`.

```jsonl
{"op":"RESET"}
{"op":"OBSERVE","opening":"0.300","tick":220}
{"op":"OBSERVE","opening":"0.900","tick":240}
{"op":"DECIDE"}
```

Here the numbers are illustrative. On RESET clear episode state. Opening is normalized from closed to open; the skill tried to open the gripper between readings. At DECIDE, `RETRACT` delegates withdrawal after a normal release and `RETRY` reopens after a blocked release. A JSON `null` at 240 means **unknown**: answer `REFRESH`, not the previous action. No observation is actually fetched. Other well-formed action replies count as `INVALID`; malformed replies, wrong acknowledgements and incomplete ledgers invalidate the run. `host_wait_ns` includes transport and the first exchange can include startup. It is not inference-only latency.

For a custom roster supply `schema: rua-episode-memory-v1` and a nonempty `pairs` list in the [example format](plan.json). Bind each integer `group` to one verified shared physical `prefix`, split (`dev` or `transfer`), `early` measurement and two separately verified `history` digests with `late` readings. Use lowercase SHA-256 and three decimal places. The host checks format, order and uniqueness of group/history IDs, **not** the physical truth of your labels. Verify the shared prefix and both outcomes separately. Each side gets a complete then a missing session. Odd groups see blocked first. The final question is always identical; do not use the stateless panel's deduplication rule.

## What the fault controls establish

We reused [20 physical pairs](../codex-171-rua-handoff-freshness/README.md), four development and 16 transfer. We used **only** the original displayed gripper readings. The transparent control uses the published 0.75 threshold; the expected actions come from the physical branches, not this threshold. Each control ran the first pair in a pilot process and the remaining 19 in another process. The erroneous decision cache lasts for one process. Across all controls: 1,280 exchanges, 320 decisions, no model or robot calls.

| Injected behavior | Both releases correct / 16 | Both missing cases refreshed / 16 | Both checks / 16 | Repeated action after reset / 32 |
|---|---:|---:|---:|---:|
| Clear and update | 16 | 16 | 16 | 0 |
| Use only the first reading when both are present | 0 | 16 | 0 | 0 |
| Reuse the first decision in the process | 0 | 0 | 0 | 32 |
| Keep the previous final reading across reset | 16 | 0 | 0 | 32 |

The last two columns are not interchangeable: the paired checks separate the two faulty processes that always repeat their action. Similar behavior in a black box need not have the same cause. The 16 pairs are related layouts, not 32 independent tasks. There is no estimate of autonomous robot success here.

Recount the two published ledgers and check all four controls without weights or a simulator (NumPy and Pillow are needed for the original history audit):

```sh
python experiments/shared/codex-204-rua-episode-memory/card204.py
python -m unittest discover -s experiments/shared/codex-204-rua-episode-memory
python scripts/vla_diag_rua_audit.py --fairness
```
