# Does camera overhead change which agent decisions can count?

[Registration](../2026-12-28-codex-150-rua-live-budget.md) · [Development receipts](pilot.json) · [Transfer receipts](transfer.json.gz) · [Timing and outcome card](card.json) · [Reusable report](../../../scripts/vla_diag_rua_timed.py)

**The same agent made the same recovery choices in all eight transfer pairs.**
Yet only 2/8 declarations arrived on time with repeated reads, versus 8/8
with same-frame caching. This was a **live 14-second deadline**, unlike
[the retrospective lower bound](../codex-149-rua-declaration-clock/README.md).
It tests the evaluator's overhead, not a new policy or an increase in ability.

## Keep the physical and reporting denominators separate

| Transfer, four layouts × two release conditions | Repeated reads | Same-frame cache |
|---|---:|---:|
| Recovery decision admitted at tick 240 | 8/8 | 8/8 |
| Full 280 ticks confirmed | 6/8 | 8/8 |
| Both terminal images delivered and model asked | 6/8 | 8/8 |
| Timely DONE or FAILED | 2/8 | 8/8 |
| Wall expiry: control / final reply | 2 / 4 | 0 / 0 |
| Physical strict among complete runs only | 4/6 | 6/8 |
| Unknown physical outcome | 2 | 0 |
| Strict but no accepted declaration | 3 | 0 |
| Strict with timely DONE | 0 | 1 |
| Correctly select both normal and blocked responses | 2/4 | 2/4 |
| Skill grants returned / issued | 216/216 | 220/220 |
| Direct ticks | 40 | 40 |

The two incomplete trials stopped at 255 and 260 ticks on normal releases.
Their physical outcomes are **unknown**, not failures or successes inferred
from the longer reference. Of the four late replies, three concerned verified
successes. No late reply is counted as `FAILED` or credited as `DONE`.
With caching, all replies arrived, but the agent called **five of six verified
successes FAILED**. Only one was acknowledged correctly; both true failures
were identified. Timing and self-assessment are different diagnostics.

* **Opportunity:** six pairs gained an accepted reply, two had one in both
  modes and none lost one. Gains occurred in both orders: 2/4 when repeated
  reads ran first and 4/4 when caching ran first. The sample is small and
  the trials are not independent draws of tasks.
* **Same workload only:** six pairs finished both motions and sent both
  questions. Within each pair, the applied actions, state history, images,
  parsed choices and physical label matched. All six cached arms were faster.
  The median paired wall reduction was 29.52% (4.394 s median difference);
  camera service fell by 62.26% while model round-trip wait was **higher** in
  five pairs. Captures went from 1,020 to 348 for these 1,020 requests per
  mode. These are paired medians, not ratios of totals or a hardware guarantee.
* **All transfer trials:** 2,195 vs 2,240 ticks; 109.75 vs 112.00 simulated
  seconds; 113.787 vs 83.806 seconds wall, including 65.141 vs 25.829 seconds
  of camera service and 35.545 vs 44.662 seconds of call waits. The arms did
  unequal work. Do **not** subtract the totals as an equal-work estimate.
* **Development, excluded above:** two pairs on layout 0. All four motions
  finished. Both repeated-read declarations were late; both cached replies
  were accepted. Strict was 1/2 in each mode. Development is not counted twice.

## Experiment boundary

The first 240 ticks execute a supplied correct route. This is **not** autonomous
routing, a continuous-physics Pace trial, or an official third-party system.
The Qwen3-VL-8B-Instruct agent gets two public RGB views, gripper opening,
instruction, update and tool history. The host receives a fresh alias choice
at 240: delegate the lift (`RETRACT`), or open directly for 20 ticks and
delegate the remaining 20 (`RETRY`). A normal release is paired with a
blocked opening at ticks 221–240. Contact records independently confirm
release on the normal side and the target held on the blocked side. At 280
only a fresh, complete two-camera observation can trigger a final question.

Twenty-Hz simulation pauses for inference. One trusted monotonic clock runs
from before the first read through reply registration. Startup, reset,
renderer construction and offline verification are excluded. An in-flight
operation can finish late; no new tick or declaration is then admitted.
The clock includes camera service, model round trips, IPC, host work and
motion. Do not add the model's internal duration again. Three simulated
readers request both views at each ten-tick boundary from 0 through 270.
They are not three planners. Mask the front view at 140 **before** caching;
this view does not go to the planner. The terminal read is a single pair.
Only sensor reuse changes, never the prompt, actions available or model cache.
One isolated CPU model process per split and a separate CPU software renderer
are used serially. Hardware load, transport and call latency can vary.

The four transfer layouts belong to one object graph, one route per layout.
These are not four new environments or unseen objects. The 20 timed trials
executed 5,555 ticks with 548/548 ten-tick skill grants returned. For each,
a separate camera-free process executed the reference command sequence and
compared requested actions, applied actions and states on the **actual prefix**.
Only a full match at 280 can inherit the [independent physical judgment](../codex-135-rua-physical-action-tree/README.md).
The 20 verification tapes are not additional timed trials. The 38 scored-workload
calls (20 distinct packets) exclude startup probes. There was no model response
reuse. All questions were also reconstructed from independent camera bytes.

## Verify or reuse

```sh
D=experiments/shared/codex-150-rua-live-budget
python "$D/card150.py"
python -m unittest discover -s "$D"
python scripts/vla_diag_rua_audit.py
```

Python 3.10+, NumPy and Pillow suffice. These recount public evidence, not
rerendering or inference. To reconstruct the actual inputs, first complete
[the independent clean build](../codex-139-rua-clean-rebuild/README.md), then
run `python "$D/card150.py" --archive "$WORK/tree40.zip"`.

For a **different policy**, use the [one-clock host](../codex-149-rua-declaration-clock/README.md)
and adapt the trusted side. After checking the **full scheduled roster** and
physical evidence, keep each resource profile separate:

```python
from scripts.vla_diag_rua_timed import timed_report

# One row per scheduled episode, including expiry. No answer is not FAILED.
rows.append(dict(key=episode_key, ticks=confirmed, wall_ns=wall,
                 camera_ns=frames.wait_ns, call_ns=sum(blocking_intervals_ns),
                 strict=physical_strict_if_complete_else_none, final=declaration_or_none))
# Once the entire split has been verified:
card = timed_report(rows, horizon=280, hz=20, limit_ns=14_000_000_000)
```

The report consumes **disjoint** host waits and a `DeclarationWindow` status,
not arbitrary policy-provided timestamps. It rejects duplicate keys but cannot
prove a complete roster, a genuine independent judge or isolation by itself.
Use `accepted` over scheduled episodes, `strict_among_complete` with the
unknown count, and `accepted_only` for the conditional confusion matrix.

To replicate **this pinned worker**, isolate its offline environment and
checkpoint as in [116](../codex-116-rua-live-takeover/README.md), with no
access to the simulator or bank. Use the 139 software EGL environment on the
trusted physics side. Supply trusted JSON argument lists to [dispatch150.py](dispatch150.py),
not executable strings from a participant. `MODEL` launches `infer116.py`
with its verified local checkpoint. `PHYS` launches `live150.py NEW_ROOT
--source BANK`; it must accept the appended `--phase` and `--pin` flags.
Use the same new private roots for both phases and inspect the pilot first.

```sh
python "$D/dispatch150.py" "$WORK/ledger" --model "$MODEL" --physics "$PHYS" --phase pilot
# Use the printed local digest of your own reviewed pilot, without LF.
python "$D/dispatch150.py" "$WORK/ledger" --model "$MODEL" --physics "$PHYS" --phase transfer --pilot-pin "$PIN"
python "$D/card150.py" --fresh "$WORK/ledger" --archive "$WORK/tree40.zip"
```

Never redispatch an unresolved request. A local pending marker, a partial
ledger or unresolved physical status calls for investigation, not a rerun.
