# Hybrid camera integration check

**Python 3.10+.** Extract the ZIP to an empty folder. No scene assets, images, checkpoints or services are included. The first command uses just the standard library; the second needs NumPy in the selected Python installation.

```sh
python -B -I -S verify.py
python -B -I verify.py --synthetic
```

The first command checks file integrity and recomputes two different things:

* **Measured**: two timed implementations delivering the same masked observations, commands and simulator states on fixed 280-tick routes. `separate` captures once per role and camera per tick. `fanout` captures once per camera and tick and produces both authorized publications immediately. A camera callback is not a count of individual GPU draws. The service timer is part of the wall timer. Neither arm runs a model. Keep the four development and 16 transfer pairs separate.
* **Hypothetical**: on one copy of the verified digest sequence, what would go wrong if every later reader got the first reader's already-published image? `extra_visible` and `missing_visible` are different violations. `same_pixels` indicates a different source role but identical black content. These counts are not observed incidents, task failures or independent trials. The ZIP contains no faulty live camera implementation.

## Validate your adapter

In a Python file at the extraction root, import your own trusted service and call:

```python
from scripts.vla_diag_rua_camera_check import check_factory
from scripts.vla_diag_rua_role_frames import RoleFrames

# Substitute your factory for RoleFrames. Pass 'separate' for per-profile capture.
print(check_factory(RoleFrames, 'fanout'))
```

The factory accepts `(capture, publish, *, version, permissions)`. Supply a new object per episode, with `bind()` (once), `read(tick, camera, profile)` and integer `requests`, `captures`, `hits`, `wait_ns` counters. If supplied, `published` counts successful transformations. Raise `ValueError` before any capture for invalid profiles, cameras and old ticks. Shape is 256 × 256 × 3, uint8. Check two generated sessions, 464 deliveries in total, with both reader orders and in-place writes to the delivered images. Compare costs only after the pixels agree.

For deployment give the trusted evaluator, not the worker, responsibility for choosing profiles and times, applying interventions, and terminating uncertain or late episodes. Use the `frames=` argument of `scripts.vla_diag_rua_deadline.CommandWindow`. Do not share a source across different renderer settings, display flags, sensor poses, episodes or robots. These tests detect specific mistakes; they cannot authenticate an arbitrary renderer, prove hardware isolation or validate a model.
