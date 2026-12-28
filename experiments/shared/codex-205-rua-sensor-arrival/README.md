# Can a supervisor distinguish capture time from delivery order?

[Registration](../2026-12-28-codex-205-rua-sensor-arrival.md) · [Frozen workers and inputs](registration.json) · [Adapter](infer205.py) · [Paired score](card.json) · [Public evaluator](../../../scripts/vla_diag_rua_memory.py)

A report captured before a skill finishes can arrive after the latest measurement. Both messages are correctly time-stamped. Does the next decision change when **only their order** changes?

The task is to follow an explicit contract when an opening attempt returns control. On each release history, the worker sees only two messages, including capture ticks. At tick 240 an opening below 0.750 calls for `RETRY`; otherwise `RETRACT`. The evaluator scores against the **independently checked physical branch**, not the threshold. After a reset the same early reading is shown but tick 240 is explicitly missing. Only `REFRESH` is appropriate, even if a valid old value is available. The system requests no new reading and executes no motion here.

* **Ordered** delivers 220 then 240. **Late** delivers 240 then 220. Each decision comes after both messages. There is no change to the capture time, numeric text, decision deadline or goal.
* The adapter clears its list on reset, appends in arrival order, neither sorts nor fills the list, and presents it to a frozen checkpoint in a single text-only generation. No previous episode or score enters the prompt. This tests **the adapter and model together**, not long-term memory inside the network. Repetition after reset does not by itself diagnose a leak.
* The [source](../codex-204-rua-episode-memory/README.md) has four development pairs and 16 transfer pairs on related layouts. Each pair includes normal release and a blocked gripper from the same prefix. Both sides get a complete and a missing session. Count a pair only if **all four decisions** are correct. Check lost and gained pairs separately; a net difference can hide changes in both directions.

## Results on recorded openings, not robot success

**The order of the two timestamps changed the 8B answer even when the two displayed openings were identical.** In all 16 blocked histories the gripper stayed closed and the rounded values at 220 and 240 matched. With the newer stamp first, the 8B worker chose retry instead of withdrawal. The rule, numbers and number of input tokens did not change. This is a presentation effect at a fixed prompt, not an improvement in recovery from adding network latency.

| Qwen3-VL-Instruct | Delivery | Normal: withdraw / 16 | Blocked: retry / 16 | Missing: refresh / 32 | All four right / 16 |
|---|---|---:|---:|---:|---:|
| 2B | 220 → 240 | 0 | 0 | 32 | 0 |
| 2B | 240 → 220 | 6 | 0 | 32 | 0 |
| 8B | 220 → 240 | 16 | 0 | 32 | 0 |
| 8B | 240 → 220 | 16 | 16 | 32 | 16 |

For 2B all 16 pairs failed the joint test in both orders, yet 16/32 decisions with a current reading changed. In chronological order it always requested a refresh, even when the reading was present. In reverse order it changed all normal-release replies to six withdrawals and ten retries; blocked replies stayed at refresh. For 8B, 16 pairs gained the joint outcome and none lost it. Neither model changed any missing-reading decisions, repeated a prior movement on missing data or produced an illegal reply. On the four development pairs the joint counts were 0 → 0 for 2B and 0 → 4 for 8B.

**Support audit (descriptive, after collection):** the 16 transfer pairs reduce to three distinct combinations of displayed readings. Each model received just nine distinct prompt texts per order across all 20 pairs. The six distinct development texts also occur on transfer. There are 320 actual decisions plus 32 setup generations, not 320 independent examples. Do not use this result to rank generalization or diagnose a specific internal mechanism. The benchmark should freeze a default presentation convention and retain the opposite order as a separate stress test, not choose the better one after seeing answers.

## Run the paired protocol with a new supervisor

Python 3.10+, no packages required for this example. From the repository root in a shell with command substitution, use fresh output paths. The example is a transparent timestamp-keyed control, **not a learned worker**.

```sh
D=experiments/shared/codex-204-rua-episode-memory
A=scripts/vla_diag_rua_memory.py
P=$(python "$A" freeze "$D/plan.json")
Q=$(python "$A" reorder "$D/plan.json" --pin "$P" --out late.json)
python "$A" run "$D/plan.json" --pin "$P" --out order-a --worker python "$D/worker204.py" updated
python "$A" run late.json --pin "$Q" --out order-b --worker python "$D/worker204.py" updated
python "$A" compare "$D/plan.json" --pin "$P" --ordered order-a/transcript.json --late order-b/transcript.json
```

Expect `retained=16` on transfer with this control. Use a new but identically configured process in each order. Keep both registration pins, and replace the two commands after `--worker` with the same trusted implementation of the [four-event contract](../codex-204-rua-episode-memory/README.md). Do not cache replies to repeated inputs or restart after each `RESET`. Compare only matching worker revisions, profiles, rosters and process boundaries. The general command authenticates the order **relative to the supplied plan**, not the origin of a worker or physical label. `compare` does not invoke a worker. Do not resubmit a pending request.

For the specific checkpoints, the command after `--worker` is `python .../infer205.py 2b CHECKPOINT RECEIPTS` or `python .../infer205.py 8b CHECKPOINT RECEIPTS`, with the path to this directory in place of `...` and a new receipt directory each time. Set `CUDA_VISIBLE_DEVICES` empty, `HF_HUB_OFFLINE=1`, `OMP_NUM_THREADS=8` and use the corresponding pinned stack. Place `--timeout 260` **before** `--worker` to allow cold startup. In a blind run isolate the worker from the evaluator, source panel, previous outputs and all private state. The public example alone does not enforce that isolation.

## Recount without checkpoints

```sh
python experiments/shared/codex-205-rua-sensor-arrival/card205.py
python -m unittest discover -s experiments/shared/codex-205-rua-sensor-arrival
python scripts/vla_diag_rua_audit.py --fairness
```

The historical recount uses NumPy and Pillow. It re-creates the two event sequences, visible text and ordered commitments, and checks the independent worker and host records, not the numerical forward pass. The [pilot](pilot.json) is the first development pair, not a separate test set. The [other records](rest.json.gz) contain the remaining 19 pairs per condition. Each worker generated a fresh answer even when the full text repeated. The first host exchange includes model setup. Decision waits include round trips and contain the model's local generation time; never add the two together. These are not robot execution times or deployment-speed results.
