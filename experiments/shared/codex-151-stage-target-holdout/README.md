# Visible as a bystander versus supervised as a target

[Registration](../2026-12-28-codex-151-stage-target-holdout.md) · [Recovered file inventory](inventory.json) · [First two](pilot.json) · [Other 118](recovered.json.gz) · [Sampled-view checker](../../../scripts/vla_diag_sampled_visibility.py)

The existing [030 adaptation runs](../codex-146-supervision-exposure/README.md)
trained on all three targets. Their swapped scenes cannot measure a holdout
of the **target object**. Here we prepare a controlled alternative without
counting the same demonstrations as new experience. There is no model score
in this inventory.

## Material recovery

The original tensors were not available in the permitted working locations.
We regenerated the D1 subset from its committed teacher, source states and
asset stack. All 120 episodes matched the archived camera, proprioception and
action files byte for byte (360 file digests). Each trajectory also matched
its 235-tick physics and event trace and terminal state on an independent
CPU replay. One A/B pair was checked first and included once. Only training
starts 20–39 were used for physical generation; 40–49 are for validation.
The same 60 starts yield two requested targets each, not 120 scenes.

Excluding all demonstrations that ask for one target leaves 80 trajectories:
40 per remaining target, 40 original and 40 swapped. The following counts
use only the two sources **containing the designated pair**. They refer to
first frames in the pool, not to optimizer steps.

| Target to withhold | Co-visible front starts | Smallest front area of either object | Both visible on wrist |
|---|---:|---:|---:|
| Alphabet soup | 40/40 | 86 pixels | 40/40 |
| BBQ sauce | 40/40 | 139 pixels | 36/40 |
| Butter | 40/40 | 86 pixels | 36/40 |

The counts use [same-frame geometry measurements](../codex-030-benchmark-execution/dev_visibility.py),
not a segmentation rerender at a later state. We verify the raw policy
channels after rotation. A positive count does not establish attention,
recognition, absence from pretraining or ability to manipulate that object.

## What counts in actual training?

First audit the [checkpoint-bound supervision ledger](../codex-148-target-pair-gate/README.md).
Wrap it as `contrast` with `schema="vla-diag-sampled-view-v1"`, `positions`
and `views`. Positions are `[sample_index, frame]` in actual optimizer order.
A sample index selects `contrast.training.samples`, not a class label. Include
all sampled positions; padding, future actions in a chunk, offline fitting
checks and failed updates are not extra positions.

For each verified image, record its zero-based ordinal, `example` digest,
frame, camera, active mask, image area, and disjoint `pixels` counts keyed
by canonical object ID. `sensor` and `policy_input` are SHA-256 digests of
the same canonical image at the two independently checked boundaries. Do not
reuse a sensor digest after a crop, mask or unverified transformation. Verify
at the public policy input, before internal model resizing. Audit the real
training forward separately. Do not send pixel counts to a model.

```sh
python scripts/vla_diag_sampled_visibility.py evidence.json --pin "$REVIEWED_DIGEST"
```

An eligible pair needs positive observations of **both** targets in an active
view during a completed update on the supervised control, same source,
template and layout as evaluation, but a different start. Multiple cameras
or frames at one start count once. The test does not infer visual absence
from a missing witness. A pass describes only this training stage. It is a
consistency check on externally audited evidence, not proof supplied by a
model's self-report. See [negative controls and a synthetic example](test_visibility151.py).

## Recount and reconstruct

```sh
D=experiments/shared/codex-151-stage-target-holdout
python "$D/inventory151.py"
python -m unittest discover -s "$D"
```

The recount uses Python 3.10+, NumPy and checked-in development metadata.
For a fresh private recovery use the [030 stack](../codex-030-benchmark-execution/factor_protocol.md),
the three pinned source assets, the same RTX 5090 EGL renderer, one idle
device per lane, and a configured LIBERO root. Set `CUDA_DEVICE_ORDER=PCI_BUS_ID`,
`MUJOCO_GL=egl`, `PYOPENGL_PLATFORM=egl`, `__GL_THREADED_OPTIMIZATIONS=0` and
`CUDA_VISIBLE_DEVICES` to the chosen single physical index. With a fresh
private `ROOT`, run `python "$D/rebuild151.py" "$ROOT" --lane -1` and verify
its reported digest against the pilot. Only then run each of `--lane 0`,
`--lane 1`, `--lane 2` with `--pin "$PILOT_DIGEST"` on that same root.
A mismatch, existing attempt or missing file is not a license to replace a
row. No historical model scores, sealed tasks or held-out examples are
required to generate training tensors.
