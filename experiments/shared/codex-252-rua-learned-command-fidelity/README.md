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

## Reproduce the complete result without a simulator

Python 3.10+; no GPU, external packages, network access or source motion files:

```sh
D=experiments/shared/codex-252-rua-learned-command-fidelity
python -B -I -S "$D/card252.py"
python -B -I -S "$D/independent252.py"
python -B -I -S "$D/test_card252.py"
```

The [main reader](card252.py) verifies the full schedule, runs the [independent reader](independent252.py) in a separate interpreter and compares all fields. For the standalone check, copy only `independent252.py`, `plan.json`, `tapes.json`, `card.json`, `control.json.gz`, `pilot.json.gz` and `shard0.json.gz` through `shard5.json.gz` together. The standalone `--json` option rebuilds all counts without reading `card.json`. Both readers reject a missing, unexpected, reordered or duplicated batch. They check **published evidence**, not the private simulator states. [The full card](card.json) has canonical digest `31659a6b799f94fb4f992769747dc3edb931a93fb7a59049f308968c56502bb5` (compact JSON, sorted keys, no trailing newline).

### What the score alone misses

Each row uses the same 63 starts. Lost/gained are *relative to that source's own f32 outcome on the same start*. A hold needs 20 further observable ticks after the first strict window. A later loss is possible. The final column is conditional on a passed hold, not all starts.

| Command source | Transport | Final strict | Lost / gained | Low-impact tolerant | First pass | Passed hold / observable | Ended in failure after passing hold |
|---|---|---:|---:|---:|---:|---:|---:|
| TBD-VLA | f32 | 8/63 | control | 8/63 | 1/63 | 8/9 | 2/8 |
| TBD-VLA | 255 levels | 6/63 | 2 / 0 | 7/63 | 1/63 | 8/9 | 4/8 |
| TBD-VLA | 15 levels | 8/63 | 2 / 2 | 8/63 | 1/63 | 9/10 | 3/9 |
| MolmoAct2 | f32 | 13/63 | control | 11/63 | 5/63 | 14/14 | 1/14 |
| MolmoAct2 | 255 levels | 13/63 | 0 / 0 | 11/63 | 5/63 | 14/14 | 1/14 |
| MolmoAct2 | 15 levels | 13/63 | 1 / 1 | 11/63 | 5/63 | 14/14 | 1/14 |

At 15 levels the strict totals match f32 for **both** sources. Only 6 of the original 8 TBD-VLA successes and 12 of the original 13 MolmoAct2 successes survive. On the MolmoAct2 trajectories the total reporting a repeated grasp increases from 7 to 9. At 255 levels TBD-VLA retains all eight original observable hold passes but loses two additional final successes. Across TBD-VLA modes, one trajectory per mode first reaches strict too late to check a hold. It is in the final denominator, not a failed hold. For the MolmoAct2 15-level comparison, only 13 follow-up opportunities are shared with the reference even though each side has 14.

The control and post-step state first differ numerically and by state digest, respectively, at tick 121 for every quantized trajectory. In each comparison 10,080 post-cut states and 63 final state digests differ. The command RMS over 60,480 arm entries per row is 0.002169 / 0.031066 (TBD-VLA, 255 / 15 levels) and 0.002243 / 0.034348 (MolmoAct2). These numbers are in normalized action units, not physical distances. Neither a state digest difference nor smaller command error alone predicts a change in the final verdict. Do not prefer a coarser interface on this evidence. This is a retrospective comparison of fixed commands after tick 120. It tests neither replanning on the altered state nor which codec is best in deployment.

## Offline transport kit

[Standalone instructions](portable.md). Build with Python 3.10+ and NumPy in a checkout. The output must not already exist. The builder runs isolated positive and negative checks in a temporary directory. Two builds contain the same 17 members (283,519 bytes, SHA-256 `e61e795191a9c5376d71b3847b8ff5b96c6bcf4906f6edd7172ce77dc1aa6a72`).

```sh
python -B -I experiments/shared/codex-252-rua-learned-command-fidelity/bundle252.py --out RUA-Transport-252.zip
# Extract to a new directory, then:
python -B -I -S check_transport.py verify
# Optional, NumPy and three actual disconnected logs required:
python -B -I check_transport.py measure --mode f32 --requested requested.npy --decoded decoded.npy --applied applied.npy
```

Do not submit the logs to a service. `measure` checks only the three local recordings, including the sign of zero. The program cannot certify the provenance of user-supplied arrays. `verify` checks the reference receipts only. The zip contains neither your logs nor the original motion files.
