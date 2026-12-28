# Did the robot stop when the instruction changed?

[Registration and parser rejection](../2026-12-28-codex-216-rua-revise-slide.md) · [Active plan](plan.json) · [Task and judge](../../../scripts/vla_diag_rua_revise_slide.py) · [Host guard](../../../scripts/vla_diag_rua_revision.py) · [First group](pilot.json.gz) · [Remaining seven](rest.json.gz)

**A valid new action ticket can carry an old plan.** In this controlled intervention all 104 delegated blocks returned correctly. Every spent ticket was rejected. Yet when we deliberately drained 20 prior commands under fresh tickets, the target moved farther after the stop update in all 25 matched opportunities. This is a fault-injection result, not a model score or the incidence of stale plans in a deployed system.

## Use the guard in a host

Use the [normal writer window](../../../docs/vla_diag_rua_quickstart.md) with a single episode budget, identifier and serialized evaluator. Put the original instruction at 0, then changes **after** the indicated number of executed ticks. The guard is for known, pre-scheduled boundaries. At the moment a request goes out:

```python
from scripts.vla_diag_rua_revision import Schedule, recount

updates = [[0, original], [150, correction]]
rule = Schedule(window, episode_id, updates)  # before tick 1
text, origin, until_change = rule.current()
# Send only `text` and permitted inputs. Save `origin` on the host with that
# request. Buffer the returned actions with this original stamp, not a new one.
```

At admission, use the stamp that came **with the cached response**. For example, for a block from a previously recorded request:

```python
frame = window.tick
text, current, left = rule.current()
if buffered_origin != current:
    # Discard and request a decision under the new text. No new wall allowance.
    raise ValueError('stale plan')
block = buffered_actions[:min(left, 20)]  # do not run the leftover tail after a change
key = rule.issue(writer, len(block), frame=frame, origin=buffered_origin)
reply = window.submit(key, block)
# Persist the ticket and verify the receipt before any next command.
if reply['status'] != 'completed' or reply['executed'] != len(block):
    raise RuntimeError('stop; resolve this receipt, never resend an uncertain command')
spans.append([frame+1, window.tick, buffered_origin])
# Once the entire horizon is confirmed:
# result = recount(episode_id, updates, spans, horizon=280)
```

`Schedule` is an opt-in protection added after this experiment. It will reject a stale origin or a block straddling a change **before** issuing a ticket. The trusted host must not bypass it, accept caller-supplied stamps, retag old actions, or keep sending the original request through a different observation channel. It cannot cancel commands already sent to hardware. For unscheduled changes use a tick-level admission boundary and separately account for commands already in flight. `recount` accepts contiguous confirmed spans, diagnoses stale intervals (even inside a span), and rejects gaps, future versions and unknown origins. Stamps identify the request, not the content or semantic quality of its answer. For a runnable host example see [test_guard.py](test_guard.py).

## Physical check

Four workspaces × two object combinations = **8 starts**. Each has two targets × two directions: **32 initial requests**, six unique target-direction instructions. These are not 32 new skills. We used three continuations per request and one stationary negative per start: **104 trajectories**. Each privileged Direct motion was checked by an independent Direct → Skill (ticks 131–150) → Direct playback. Raw 7-D command bytes, full sampled state history, observations and the shared 280-tick horizon matched. These replays do not double the denominator. No camera or model was used. The 14 seconds are simulated control time, not wall latency.

At the end of tick 150 the host either keeps the original request, or asks for immediate withdrawal. Both stop branches share the prefix with the original. `flush` retreats from tick 151. `drain` reuses the exact original commands through tick 170 and retreats from 171. That is **one second of simulated action**, not an inserted one-second wall sleep. The old skill is never granted another turn. We retain the original BDDL goal for diagnostics, not as the new stop target.

| Endpoint or intervention | Denominator | Result |
|---|---:|---:|
| Keep: destination and released for final 20 ticks | 32 | 27 |
| Keep: strict / tolerant including trajectory limits | 32 | 8 / 8 |
| In contact and moving at the registered cut, not yet in zone | 32 | 25 |
| Already beyond a path limit before or at the cut | 25 | 20 |
| Flush: strict / tolerant stop | 25 | 5 / 5 |
| Drain: strict / tolerant stop | 25 | 0 / 0 |
| Stop passes: flush only / drain only / both / neither | 25 | 5 / 0 / 0 / 20 |
| Peak movement after update, median: flush / drain | 25 | 11.682 / 23.851 mm |
| Median within-request increase, drain minus flush | 25 | 12.296 mm |

A stop opportunity requires finger contact at 150, 20–<70 mm progress, no prior zone entry and ≥1 mm of signed travel during finger contact. The other seven requests had no contact at 150. They still count for keep. Stop requires ≤10 mm peak 3-D displacement from tick 150, not just the final position. Both tasks require support and withdrawal for the last 20 ticks. Target height change must stay within 5 mm, tilt within 10°, other bodies within 10 mm and 10°. Strict also forbids robot contact with bystanders. Touch on two fingers, contact geometry and support gaps outside the terminal window are descriptive. No bystander contacts occurred. This new protocol does **not** rescore the [stopped slide pilot](../codex-213-atlas-slide-handoff/README.md).

All five changed strict outcomes were cream cheese on **three** starts. Soup (13 opportunities) and macaroni (7) already violated path limits before or at the update. This timing breakdown is supplementary; it cannot be used to drop those failures or to turn the 5/25 into a headline 5/5. Among the 32 original requests, the 24 trajectory violations all began by the cut. All 1,840 two-finger keep samples showed same-side geometry, not inward-facing contact. Contact samples are not statistical units. Neither the scripted trajectory nor success on one object demonstrates general language following.

```sh
D=experiments/shared/codex-216-rua-revise-slide
python "$D/card216.py"
python -m unittest discover -s "$D"
```

The Python 3.10+ recount verifies published reduced signals and receipts; the guard integration test also uses NumPy. Raw commands and simulator state are not public. The first parser preflight failed before any simulation. Only the corrected typed-object syntax was executed. The full card SHA-256 is `1fd68410ecdd5fd06e6be13877c8df06f7ac3f5ff46f3d9ea4730a98f3d81f18`.
