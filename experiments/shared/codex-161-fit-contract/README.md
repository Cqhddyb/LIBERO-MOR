# Does the action survive the training and inference codecs?

[Registration and failure log](../2026-12-28-codex-161-fit-contract.md) · [Source controls](../codex-152-target-rotation/README.md) · [Pilot](pilot.json) · [Other eleven](remaining.json) · [Counts](card.json)

**No mismatch detected at the stored-frame boundary.** This is not a successful
policy fit. The 24 training checks in the target rotation used only 12 different
demonstrations from six starts. We examined those 12 once each, before making
any new predictions. Version 1 stopped before its first comparison because it
rejected a null `action` field. Version 2 checks that the field is present and
exactly `None` on a query. No example, sign, tolerance or horizon changed.

| Check | Result |
|---|---:|
| Two images, state, prompt tokens and masks agree between batch and single query | 2,820 / 2,820 frames |
| Maximum absolute state / command normalization difference vs NumPy | 0 / 0 |
| Target slots in 50-step windows, real / repeat-last padding | 126,300 / 14,700 |
| Valid command slots checked after decoding the first ten (overlapping) | 27,660 |
| Positive close / negative open / reversed | 14,640 / 13,020 / 0 |
| Largest absolute error before clipping, native [-1,1] units | 8.63 × 10⁻⁸ or less |

A stored frame at zero-based `t` precedes command `t`. The teacher closes
from 65 through 186 inclusive. These checks start at the saved CHW images
and eight-scalar pose. They do not establish what a camera or quaternion
conversion should have been, or how a robot responds to a predicted command.

## Why the training loss is not a seven-axis controller score

The fixed implementation consumes `actions_id_pad`. Its outer reduction masks
padded **times** but divides by 50 × 32, not by valid frames × 7. The remaining
25 zero-target channels are part of this loss, though not sent to the robot.
We replaced only the inner loss with constants (1 on seven channels, 2 on the
other 25). All 2,820 windows matched `57 × valid_length / 1600`, also checking
the mean per batch. This is an implementation check, **not** a measurement of
which channels explain a real loss reduction.

Each archived adaptation sampled 4,800 windows; 212,812 of their 240,000
positions had labels. The first command was supervised 80 times and the last
1,112 times, counting overlapping windows. See `training_per_arm.by_phase`
for the separate counts of window starts and labels. These are not counts
of independent motions, and the fit gate in 152 stays failed.

## Verify and apply to a different adapter

```sh
D=experiments/shared/codex-161-fit-contract
python "$D/contract161.py"
python -m unittest discover -s "$D"
```

The public check uses NumPy and the pinned summaries, not private arrays.
For your own repeat-last MEAN_STD adapter, use the Python helper below. Feed
it the *known labels*, not predictions, through the actual preprocessing and
decoding paths. Reject the comparison on a `ValueError`.

```python
from scripts.vla_diag_chunk_contract import check_chunk

check_chunk(native_actions, zero_based_starts, labels=normalized_training_chunks,
            is_pad=boolean_time_mask, decoded=postprocessed_label_prefixes,
            mean=action_mean, std=action_std, gripper=6)
```

`native_actions` has shape `[time, axes]`, labels `[batch, width, axes]`, the
mask `[batch, width]` (true = padding), prefixes `[batch, execute, axes]` before
clipping and statistics `[axes]`. Commands must be finite and bounded; gripper
targets must have nonzero sign. Other codecs require their own reference.
For a private replication on the original stack, [probe161.py](probe161.py)
accepts `--root DEMOS --base BASE --out NEW/pilot`. Check the resulting
canonical receipt and supply its digest via `--pin` with `--out NEW/remaining`.
Never merge a replication with the archived set.
