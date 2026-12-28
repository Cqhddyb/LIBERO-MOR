# Let each robot resume when its own answer is ready

[Registration](../2026-12-28-codex-230-rua-independent-dispatch.md) · [Plan](plan.json) · [Scheduler](../../../scripts/vla_diag_rua_ready.py) · [Pilot](pilot.json) · [Transfer receipts](transfer.json.gz)

**In every transfer wave at least one robot got an answer before the last robot formed its question.** Across all 32 transfer executions that happened 23 times. Each wave has four slots, so at most three can be early. All 32 matched their own [serial and reversed-dispatch references](../codex-229-rua-live-fleet-parity/README.md) on authorized observations, writer assignments, hand-backs, requested and applied controls, and the complete state stream. All four episode clocks overlapped in 8/8 waves.

At tick 240 each simulator asks an external deterministic rule whether to reopen the gripper or delegate a retreat. Compare the instant the simulator receives its answer to the **latest** question-ready stamp among the four simulators in that wave. Ties do not count as early. Receiving an answer does not mean finishing a recovery. The remaining 40 ticks were physically executed and verified separately. All 8,960 ticks, 432/432 delegated block returns, 320 direct ticks and 512 RGB reads from 256 captures were confirmed in the new arm. No agent score was added.

| Same 32 requests, different runs | Serial reference | Wait for all, reverse dispatch | Independent dispatch |
|---|---:|---:|---:|
| Median wait from question to answer received | 17.77 ms | 159.50 ms | 16.78 ms |
| Before worker submission, sum | 0.040 s | 7.341 s | 0.035 s |
| Submission to dispatch, sum | 0.532 s | 0.860 s | 0.495 s |
| Dispatch to receipt, sum | 0.003 s | 0.005 s | 0.009 s |
| All hand-back waits, sum | 0.575 s | 8.206 s | 0.538 s |

The first two columns are existing controls. Only the last column is new. Times are rounded separately. Do not infer a specific speedup from these different runs. Sums cover all robots; they are not throughput. The earlier four-way control deliberately waited for all inputs and reversed delivery. Here only collection of the finished receipts waits for all slots. The 120-second episode guard remains unchanged. Simulation is lockstep. The rule uses only gripper opening for its choice, not learned inference. Neither this rule nor four short concurrent episodes tests the capacity of a shared model server. The development split was separate: 6/8 early in two waves with all eight traces matched.

## Integrate the scheduler

For a trusted evaluator with bounded, independent transports, Python 3.10+ standard library:

```python
from scripts.vla_diag_rua_ready import Endpoint, ReadyWave

wave = ReadyWave(Endpoint(port.slot, port.episode, port.receive, port.query,
                          port.current, port.deliver) for port in active_ports)
receipts = wave.run()  # replies are sent inside each lane, not after this call
```

* `port.slot` and `port.episode` are distinct host-managed strings, with a fresh episode on every reset. `receive()` waits for and verifies a live question. It returns the [original host binding](../../../scripts/vla_diag_rua_replies.py), including an **absolute deadline from the original episode clock** and a digest of all authorized input. Keep images, current question and transport together in that port. Use one monotonic clock on the host, not timestamps from unsynchronized machines.
* `query()` takes no arguments. Send only the authorized payload to the policy and validate the response on the trusted side. Return a menu word. Never supply a simulator, episode ID, authorization or evaluator label to a policy. Each port must have a bound, thread-safe route to its own worker. Do not concurrently read a shared unframed response pipe.
* `current()` checks that the slot is still waiting for the same request. `deliver(question, word)` must recheck the binding and expiry at the receiver before allowing action on the original clock. A `sent` receipt does **not** establish execution. Keep independent motion receipts; stop on uncertain status. The [example adapter](live230.py) uses a separate evaluator pipe for each persistent simulator.
* Keep timeouts on every adapter operation. A blocking callback can delay final collection; Python threads do not preempt physical operations. If a callback raises, other slots may already have moved. Never resubmit the wave. Maintain an independent persistent reservation registry across runs. This optional scheduler does not change any existing default.

## Verify or reproduce

```sh
D=experiments/shared/codex-230-rua-independent-dispatch
python -I -S "$D/test_ready.py"
python -I -S "$D/card230.py" transfer --json
python "$D/plan230.py"
python -m unittest discover -s "$D"
```

The first two need only the standard library. The other checks require NumPy and Pillow. For the live check prepare a [rebuilt bank and Linux software EGL environment](../codex-139-rua-clean-rebuild/README.md#generate-new-sensor-bytes-and-motion) with `WORK/bank` verified. The earlier reference arms are already in the repository. Use a new directory and inspect the private pilot before enabling further execution.

```sh
python "$D/live230.py" "$WORK/ready" --bank "$WORK/bank"
# PILOT_DIGEST must be the canonical VERIFIED value from your own run.
python "$D/live230.py" "$WORK/ready" --bank "$WORK/bank" --pilot-pin "$PILOT_DIGEST"
```

For a new ledger, call `plan230.validate(part, data)` from this directory (the `data` argument is your parsed `ledger.json`). To recount the same measurements use `card230.summarize(part, data, card230.load(card230.BEFORE, part), plan)`, where `plan` is the parsed `plan.json`. Timings and hence file digests can vary. Do not replace the published measurements.
