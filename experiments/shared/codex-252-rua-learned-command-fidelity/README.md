# Does a continuous hand-off preserve the motion of a learned skill?

[Registration](../2026-12-29-codex-252-rua-learned-command-fidelity.md) · [Original screening](../codex-201-rua-outcome-blind-holds/README.md) · [Assignment](plan.json) · [Source commitments](tapes.json) · [Codec](../../../scripts/vla_diag_rua_suffix_codec.py)

A correct task label and the right skill do not guarantee that its output survives the interface. This is a **fixed-command transport control**. It changes neither the choice of controller nor any of its predictions. A stored action after a disturbance may no longer suit the resulting observation. Do not interpret this as a closed-loop policy score, recovery behavior, or a test of real robot actuators.

- Keep the 63 admitted pairs from the earlier study. Do not restore the five excluded starts. Each start has one assigned request and two different learned 280-tick trajectories: TBD-VLA and MolmoAct2. The workspace counts are 17 main, 18 kitchen, 16 living, 12 study. The original 68-start score remains unavailable.
- Pass the first 120 ticks unchanged, a boundary shared by 12- and 10-command chunks. For ticks 121–280, pass arm increments through the [same codec as the fixed-skill control](../codex-142-rua-command-fidelity/README.md). For scale `s=127` or `s=7`, encode as a signed integer `round_even(x*s)` and decode to float32 by dividing by `s`. This yields 255 or 15 levels including zero. Never edit the gripper channel. This tests only normalized seven-channel OSC commands, not a full-body action format.
- Compare the actual wire bytes, the numeric arm values and the physical state **separately**. A negative float rounded to zero can leave a negative-zero bit in a floating implementation. An integer channel cannot send that sign. The two zeros have the same numeric value. `first_wire` can therefore precede the first numeric change; neither proves the robot moved.

## Check a codec without a robot

```python
# From a checkout with scripts/ on PYTHONPATH. Keep command arrays private.
from vla_diag_rua_suffix_codec import transform, verify, divergence
sent = transform(tape, 'q127')  # float32 [280,7] in [-1,1]
report = verify(tape, sent, 'q127')  # or supply your actual decoded array
# Optional: one independently recorded digest per post-step state
changes = divergence(original_states, transmitted_states, report['first'])
```

Run `python -B experiments/shared/codex-252-rua-learned-command-fidelity/test_suffix252.py` for synthetic byte probes and a check of the released admissions. This does not simulate, generate commands, or access private traces. The registration reader verifies correspondence to public commitments; it cannot authenticate unpublished tapes by itself.

## How to check a command channel

1. Keep the original request, reset, controller source and verifier fixed. Require a fresh identity replay with all 280 post-step state digests and the complete physical verdict equal to the original. Do not infer precision sensitivity from a failed control.
2. Follow the codec example above. Record the *actual* transmitted and applied arrays separately. Reject gripper changes, alterations at or before tick 120, or a state difference before the first numeric change. Repeat the transmitted commands without a controller in a fresh process and compare every command, state and event.
3. Only after verifying the complete externally fixed sample, pass one `{f32, q127, q7}` triple per source trajectory to the [process counter](../../../scripts/vla_diag_rua_precision.py) `panel` (one call per source). Each mode supplies `wire` (the report above or null for identity), `change` (the state comparison) and `physical.process` in the [Atlas event format](../../../scripts/vla_diag_atlas_metrics.py). The [receipt reader](audit252.py) checks the published portion against the preassigned conditions and separate batch digests. The counter alone does **not** bind a new user's data to a roster.
4. Read paired cells as **left = original**, **right = changed**. A count tie can hide both losses and gains. `relaxed` allows receiver contact; `tolerant` permits retries but checks bystander motion and contact across the rollout. These are different checks. `strict20` needs 20 more ticks after the first strict window, with paired counts restricted to common opportunities. `lost_after_pass` counts trajectories passing that window but failing at the end.

### Recount the released prefix without a simulator

```sh
D=experiments/shared/codex-252-rua-learned-command-fidelity
python -B -I -S "$D/test_precision252.py"
# Supply --shard SHA256 once per released shard, in order. Use the receipt
# commitments in the log, NOT the request hashes in step 06.
python -B -I -S "$D/audit252.py"
```

The reader requires both pilots and the exact released prefix. It rejects gaps, a missing alternative, a changed source or incompatible event data. Its output is **coverage only** even after the full set arrives. Replays for verification are not additional policy trials, and a pending receipt is not a failed task.
