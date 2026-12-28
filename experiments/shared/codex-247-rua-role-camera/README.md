# Distinct planner and skill views from the same camera

[Registration](../2026-12-29-codex-247-rua-role-camera.md) · [Host service](../../../scripts/vla_diag_rua_role_frames.py) · [Frozen routes](plan.json) · [Offline reader](card247.py)

Use an independent host process. Do not give a policy the service, renderer, caller identity, joint observations or receipts. A planner and its skill can have different public images even when they use the same physical cameras. Deduplicating **published** images by camera alone can reveal the wrong half of an image. Keeping a full cache per reader can charge the same capture twice.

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
python -B -m unittest discover -s "$D"  # NumPy and Pillow; synthetic data only
```

Plan digest: `371f1468746bedf75c850c6a72d12d06c08725d90e13b0b0aeb89bd15201ac9e`. The trusted host checks every exposed and covered pixel before continuing. Public hashes allow a reader to verify equality between the two paths and consistency with the original full-view commitments, not to reconstruct a crop or prove honest rendering. No model calls or new task scores.
