# Distinct planner and skill views from the same camera

[Registration](../2026-12-29-codex-247-rua-role-camera.md) · [Host service](../../../scripts/vla_diag_rua_role_frames.py) · [Frozen routes](plan.json) · [Offline reader](card247.py)

Use an independent host process. Do not give a policy the service, renderer, caller identity, joint observations or receipts. A planner and its skill can have different public images even when they use the same physical cameras. Deduplicating **published** images by camera alone can reveal the wrong half of an image. Keeping a full cache per reader can charge the same capture twice.

## What changed on the 16 transfer pairs?

**All 16 finished faster with shared capture.** Median within-pair wall reduction was **35.63%** (median difference 2.746 s); camera service dropped by **46.50%**. The median wall reductions were 36.35% over the eight separate-first pairs and 34.97% over the eight shared-first pairs. All 3,712 paired deliveries agreed byte for byte. The simulator received the same actions and followed the same state history on both paths and in a separate no-camera replay of each route.

| [Transfer receipts](transfer.json.gz) · [Recount](transfer-card.json) | Separate role caches | Shared capture, distinct publications |
|---|---:|---:|
| Completed episodes / scheduled | 16/16 | 16/16 |
| Reader requests | 3,712 | 3,712 |
| Sensor calls | 1,856 | 928 |
| Authorized image transformations | 1,856 | 1,856 |
| Returned grants / issued | 432/432 | 432/432 |
| Direct ticks / total ticks | 160/4,480 | 160/4,480 |
| Sum of wall intervals, s | 119.407 | 74.989 |
| Camera service **inside** wall, s | 92.016 | 47.715 |

The [four development pairs](pilot-card.json) also matched and are excluded from this table. These are four related transfer layouts, not 16 independent scenes. The paired medians are not ratios of totals. Camera service covers a trusted sensor callback including RGB and depth production, but only authorized RGB was delivered. The host clock runs from before the first read through the last observation check; setup, resets and independent replay are outside it. No episode hit the 120 s safety guard. This is a CPU software-rendering control on fixed commands, not a speedup in model inference or a change in success rate. There is no justification to reduce the time allowed to one agent.

## Connect your camera

```python
from scripts.vla_diag_rua_role_frames import RoleFrames
from scripts.vla_diag_rua_deadline import CommandWindow

# capture(camera) -> uint8[256,256,3]; trusted deterministic publish(tick, camera, role, copy)
frames = RoleFrames(capture, publish, version='fixed-display-mask-v1',
                    permissions={'planner': ('front', 'wrist'), 'skill': ('front', 'wrist')})
host = CommandWindow(text, initial, step, frames=frames, budget=280, wall_ns=120_000_000_000)
# The evaluator selects the authenticated caller's profile, never a string sent by the policy.
public = host.read('front', frame=0, profile='planner')
```

Only share the capture if the raw sensor configuration is identical. Active site visibility, renderer flags, camera pose and time must match. For different capture configurations use separate sources. Create a new service after every reset. On a publication or capture error stop the episode. The callbacks are trusted and must not keep or forward raw buffers. Eager fan-out charges each authorized transformation even if one reader ultimately does not request it. Count actual `requests`, `captures`, `published`, `hits` and `wait_ns`. A hit avoids a new sensor call. Service time is inside the host wall clock.

**Controlled comparison.** Use the [CPU asset rebuild](../codex-139-rua-clean-rebuild/README.md) and software EGL, not the live leaderboard. The planner sees all front pixels and the left half of the wrist image. The skill sees the right half of the front image and the full wrist image. Both front images are black at tick 140. At ticks 0 through 280 in steps of 10, both readers request both cameras twice. Reverse reader order for the second pass and mutate every delivered array after reading. Compare the original per-profile cache with the shared-capture service in counterbalanced order. The earlier [single-profile study](../codex-147-rua-camera-budget/README.md) anchors the two full images at every observation; it is not a third timed condition.

```sh
D=experiments/shared/codex-247-rua-role-camera
python -B -I -S "$D/card247.py" plan  # no third-party libraries
python -B -I -S "$D/card247.py" pilot
python -B -I -S "$D/card247.py" transfer
python -B -m unittest discover -s "$D"  # NumPy and Pillow; synthetic data only
```

Plan digest: `371f1468746bedf75c850c6a72d12d06c08725d90e13b0b0aeb89bd15201ac9e`. The trusted host checks every exposed and covered pixel before continuing. Public hashes allow a reader to verify equality between the two paths and consistency with the original full-view commitments, not to reconstruct a crop or prove honest rendering. No model calls or new task scores.

For new timings, rebuild the [original verified action bank](../codex-139-rua-clean-rebuild/README.md) first. Keep its CPU-only Python environment, software EGL and thread limits. Use a fresh private `$OUT`, not this experiment’s reservations. Run the development command once, review it and use your own canonical `ledger` digest as `$PIN` before any transfer. Do not restart a partial attempt.

```sh
python -B "$D/run247.py" "$OUT" --bank "$WORK/bank" --pilot
python -B -I -S "$D/card247.py" pilot --ledger "$OUT/pilot.json"
python -B "$D/run247.py" "$OUT" --bank "$WORK/bank" --finish "$PIN"
python -B -I -S "$D/card247.py" transfer --ledger "$OUT/transfer.json"
```
