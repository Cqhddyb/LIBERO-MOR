# Does changing the command change the grasp?

[Study](../2027-01-01-codex-457-rua-gripper-semantics.md) · [Original physics](../codex-446-atlas-native-lift/README.md) · [Three-path transport](../codex-456-rua-physical-motor/README.md) · [Interventions](plan.json) · [Code](../../../scripts/vla_diag_rua_grip_mapping.py)

## Check your adapter at three different boundaries

1. **Units and direction.** Run the [disconnected calibration](../codex-238-rua-takeover-gripper-contract/README.md) separately on the direct and delegated writers. Inspect encoder and decoder independently. A pair of sign errors can cancel.
2. **Delivered commands.** Compare both copies of a recorded episode. Keep them private. Do not derive the “received” tape from the expected mapping. The input files below must be 2-D little-endian float32 `.npy` arrays, one seven-component normalized OSC command per row. These are offline negative controls, never instructions to a real robot.
3. **Physics.** On a known simulator and actuator, compare complete state and contact records, not just task grades. A distinct command does not necessarily change motion; an equal terminal grade does not establish equal motion. Record both successful and failed attempts.

```sh
# Preview only; use --received with an actual output from a disconnected test codec.
python -B -I scripts/vla_diag_rua_grip_mapping.py private-original.npy sign
python -B -I scripts/vla_diag_rua_grip_mapping.py private-original.npy reverse --received private-received.npy
# Recompute the study from the public receipts. Python 3.10+ and NumPy, no simulator or GPU.
D=experiments/shared/codex-457-rua-gripper-semantics
python -B -I "$D/grip457.py"
python -B -I "$D/reader457.py"
python -B -I -m unittest discover -s "$D"
```

## How to read this experiment

**One start, five original trajectories** (one MolmoAct2 and four TBD-VLA), not a policy comparison. We kept every tick of all six arm channels bitwise fixed. The original trajectories had already passed a separate physics replay. The recorded instructions were unchanged. The interventions are open-loop: later commands are not adapted to a diverging scene. This does not measure agent recovery or dynamic skill selection.

- `sign` discards magnitude only. `nearest3` rounds to the nearest of −1, 0 and +1 with ties away from zero. Both changed 1,392 of 1,400 values. In these particular records, **every** nearest-three tape was identical to its sign-only counterpart. Thus the deadband had no independent test opportunities. Five duplicated conditions were not executed.
- `reverse` flips only the gripper direction while retaining magnitude, changing all 1,400 values. Nothing was learned or sampled again. These three encodings are experimental controls, not a description of any other benchmark.
- The locked robosuite 1.4.1 `PandaGripper.format_action` uses the sign of the input to increment an internal actuator setting and clips that setting. This is not a general model of all grippers. Do not change the public continuous interface to fit this backend.

## What actually moved?

[Ten new treatments](treatments.json.gz) × 280 steps at 20 Hz. Each had one independent, no-render CPU replay. The reference is **not** a new execution. Counts below are paired against the same five source streams.

| Gripper | Same full states, pose/contact stream and judge signals as native | Target grip | Held high for 1 s | Nominal last 20 | Strict | Tolerant |
|---|---:|---:|---:|---:|---:|---:|
| Native | reference | 1/5 | 1/5 | 2/5 | 0/5 | 0/5 |
| Sign only (= nearest-three here) | 5/5 | 1/5 | 1/5 | 2/5 | 0/5 | 0/5 |
| Reversed | 0/5 | 1/5 | 0/5 | 5/5 | 0/5 | 0/5 |

Polarity reversal made the **terminal-only** check look better in three pairs, but removed the only sustained lift. In the MolmoAct2 12 cm butter request, peak height fell from 207.523 mm (hold satisfied at tick 168, return and safety failed) to 1.035 mm. In the two TBD-VLA pudding requests, the wrong object (butter) went from peaks of 241.024 and 234.400 mm to zero lift. A three-tick grip on the wrong object was still detected in both. The requested pudding was never grasped. An unchanged object can look like a successful return if the judge never checks that it left the surface.

For all five reversals the first different **state** block was ticks 1–10 and the first different **pose/contact** block ticks 31–40. Those are intervals, not exact times. A different signal (including end-effector clearance) can appear earlier. See [individual paired results](summary.json).

The [reader](reader457.py) recomputes grades from recorded signals, checks commitments, and counts distinct treatments. It cannot simulate from commitments alone. Raw commands and sensors remain private. No native task was strictly or tolerantly successful, so these observations cannot estimate a policy success-rate loss or establish an architectural or training cause.
