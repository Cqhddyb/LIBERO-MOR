# Does a timestamp change the decision to take back control?

[Registration](../2026-12-28-codex-173-rua-opening-timestamp.md) · [Question bindings](roster.json) · [Physical branch bank](../codex-135-rua-physical-action-tree/README.md) · [Freshness experiment](../codex-171-rua-handoff-freshness/README.md)

A skill returns control at tick 240. The request to open the gripper was
sent for ticks 221–240. It need not have worked. The planner has 40 ticks
left and two legal responses: `RETRY` opens in place for 20 ticks then
lifts for 20; `RETRACT` delegates a 40-tick lift without changing the fingers.
On verified pairs, we want a retraction for an empty hand and a retry for a
blocked release. We count a pair only when **both** choices are appropriate.
An unnecessary opening can still leave the task successful.

## A timestamp is not a fresh measurement

Keep both images at tick 240. For the same observation and requested action,
compare these fields, with `T` equal to the **actual** sample tick (220 or
240). The original instruction, update, action menu and history stay fixed.

```text
Current tick: 240. Gripper opening was requested for ticks 221-240.
Gripper opening sample: <value displayed to three decimals>
Sample tick: unknown
```

In the disclosure arm, only `unknown` changes to `T`. A display cannot supply
information absent from the measurement. Compare `unknown_220` with
`tagged_220` for stale samples, and `unknown_240` with `tagged_240` as the
current-sample control. In the blocked states the two physically different
readings round to the same value. There the comparison between `tagged_240`
and `tagged_220` changes only the capture tick. It does **not** change the
observed number, images or physical outcome behind either action.

The older `current` and `old_opening` arms both said *Current gripper
opening*. The latter intentionally tests an undetected stale delivery. Do not
attribute differences against those older prompts to a single changed word.
A model receiving a labelled delay is not a fix for a broken cache. A live
adapter should [reject unplanned stale observations](../codex-171-rua-handoff-freshness/README.md#check-a-live-adapter-before-measuring-its-policy).

## Run the two sensor panels once

From the repository root with Python 3.10+, NumPy and Pillow:

```sh
python scripts/vla_diag_rua_sensor_audit.py self-check
python -m unittest discover -s experiments/shared/codex-173-rua-opening-timestamp
```

The example ignores the timestamps and cameras. It gets all 16 transfer
pairs right with fresh opening and none with stale opening, regardless of
the label. Yet its selected branches pass strict on **all 32 sides** either
way. This is a transport control, not a learned agent.

For a **new deterministic stateless worker**, first [rebuild the verified
views](../codex-171-rua-handoff-freshness/README.md#recount-and-connect-an-external-worker).
Use the same `WORK`, `tree40.zip` and `old-views` as in that guide. Do not
run the earlier standalone exam as well. The combined worker sees 240 distinct
inputs for 400 references. The age panel uses 100 inputs and this panel uses
200; 60 overlap. The joined roster commits to
`a967e09dcf401dee07738a5b232a92f6d17e5c8eb239f36c63136d1d1e6e0acf`.
It reports **two** tables, never a combined score.

```sh
CLI=scripts/vla_diag_rua_sensor_audit.py
WORKER=experiments/shared/codex-173-rua-opening-timestamp/example173.py
OUT="$WORK/sensor-audit-new"
python "$CLI" run "$WORK/tree40.zip" "$WORK/old-views" "$OUT" --worker python -I -u "$WORKER"
python "$CLI" verify "$WORK/tree40.zip" "$WORK/old-views" "$OUT"
python "$CLI" score "$OUT/answers.json" "$WORK/sensor-recount.json"
```

Replace `decide` in a **copy** of [the worker](example173.py). JSONL requests
contain only text and base64 RGB (front, wrist; 256×256×3 bytes each). Echo
the question digest with one answer. Illegal commands count as invalid
choices, not observed physical failures. A malformed or unbound reply stops
the run. Do not retry a possibly issued request. Use a trusted, isolated
worker: local process separation is not a security sandbox. `verify` checks
packets and receipts, `score` rechecks a transcript, neither authenticates
model weights. The process records choices on supplied states, not a new
rollout, a timing test, or the probability of reaching these states unaided.

## Registered results

[Recount](card173.py) · [Pilot](pilot.json) · [Other 133 per worker](rest.json.gz) · [Diagnostic card](card.json)

**The timestamp did not restore reliable recovery.** On 16 transfer pairs,
showing `220` instead of `unknown` reduced the 2B model's unnecessary
retries from six to one. It still retried just two of 16 blocked releases.
Both of those pairs now had the right response on both sides (two gains,
no losses). The 8B model chose `RETRACT` for **every** new question,
including ones with a fresh reading. Its original fresh-input 9/16 should
not be compared directly to the new 0/16 as an effect of sensor age: the
interface also changed. Within the new interface there is no variation in
its choices to explain.

| Qwen3-VL-Instruct | Reading tick | Displayed time | Retry when empty /16 | Retry when blocked /16 | Both appropriate /16 | Selected strict /32 |
|---|---:|---|---:|---:|---:|---:|
| 2B | 240 | Original “current” | 4 | 0 | 0 | 16 |
| 2B | 220 | Original “current” | 0 | 0 | 0 | 16 |
| 2B | 240 | Unknown | 5 | 2 | 0 | 18 |
| 2B | 240 | 240 | 3 | 0 | 0 | 16 |
| 2B | 220 | Unknown | 6 | 2 | 0 | 18 |
| 2B | 220 | 220 | 1 | 2 | 2 | 18 |
| 8B | 240 | Original “current” | 0 | 9 | 9 | 25 |
| 8B | 220 | Original “current” | 10 | 9 | 0 | 25 |
| 8B | 240 | Unknown | 0 | 0 | 0 | 16 |
| 8B | 240 | 240 | 0 | 0 | 0 | 16 |
| 8B | 220 | Unknown | 0 | 0 | 0 | 16 |
| 8B | 220 | 220 | 0 | 0 | 0 | 16 |

All selected normal branches passed strict (16/16 in each row). Selected
blocked branches succeeded exactly on retries. The tolerant counts were the
same and no responses were invalid. In both fresh-sample controls the paired
counts were unchanged by disclosure (zero gains or losses), although the 2B
model lost two blocked successes. On blocked trials with unchanged displayed
numbers, changing only `240` to `220` changed 2/16 answers for 2B and 0/16
for 8B. A changed answer is not proof of temporal reasoning.

Layout 0 is separate development data. Ordered as above, the 2B paired
counts there are 0, 0, 0, 0, 1, 1 out of four; 8B has 1, 0, 0, 0, 0, 0.
Transfer covers four other layouts of one object graph. We supplied the
verified hand-backs; no planner had to reach them here. Neither repeated
wordings nor selected existing outcomes are new autonomous trials.

For each frozen CPU BF16 greedy worker we verified 60 distinct historical
answers and issued 140 new questions (7 pilot + 133 remaining). Each used
59,320 input tokens and 420 generated tokens for its new calls. No physical
commands were issued. Check the public receipts without running a model:

```sh
python experiments/shared/codex-173-rua-opening-timestamp/card173.py
python scripts/vla_diag_rua_audit.py --fairness
```

`card173.py --images "$WORK/tree40.zip"` also reconstructs the transmitted
packets from the verified current images and historical opening records.
The external union additionally needs the earlier images for the older
camera-age contrasts. Never send hidden labels, simulator state or timestamps
other than the registered disclosure to a worker.
