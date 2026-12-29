# RUA action transport: offline verification and adapter measurement

This kit never loads a policy, connects to a robot, runs a simulator, or writes to an actuator. Use Python 3.10 or later. Extract it into a new directory. Check the externally supplied archive digest before use. `checksums.json` detects accidental drift; it is not an authenticity guarantee.

## 1. Verify the published evidence (standard library only)

```sh
python -B -I -S check_transport.py verify
```

The program binds the assignment, three command commitments per trajectory, and all eight receipt files, reconstructs the card, and prints the reference summary. No logs from you are assumed: `external_measurement` is null. The canonical card SHA-256 is `31659a6b799f94fb4f992769747dc3edb931a93fb7a59049f308968c56502bb5`. Use `python -B -I -S independent252.py --json` for the full recount without relying on the stored card. The kit does not contain motion or image data and cannot rerun physics.

The 63 paired starts are the eligible subset of 68 allocated in four workspaces. Five pairs were excluded for device eligibility. Each start has two different historical controller trajectories. Each trajectory has a float32 control and two fixed-command alternatives. The 252 alternatives are not 252 new tasks. No feedback or replanning occurs after the change. This is not a live agent score.

`left_only` means success lost relative to the original; `right_only` means gained. With 15 levels, TBD-VLA retains 6 of 8 original strict successes, loses 2 and gains 2. MolmoAct2 retains 12 of 13, loses 1 and gains 1. The totals tie in both cases. With 255 levels the final strict totals are 6 and 13 respectively. The 20-tick hold is assessed only when there is enough time remaining. A passing hold does not guarantee final success. These observations do not establish the best precision for deployment.

## 2. Check your own recorded transport (NumPy)

From a **disconnected** host or trusted test fixture, independently log all three stages for the *same* episode, in order, in separate `.npy` files. Use uncompressed little-endian float32 arrays of shape `(280, 7)` in `[-1, 1]`, with the gripper last. No pickles. Do not pass three copies of the same file or a computed reference in place of a measurement. The program can check equality, not how logs were acquired. It cannot detect a swapped pair of byte-identical files or certify the actual robot's response.

```sh
python -B -I check_transport.py measure --mode q127 --requested requested.npy --decoded decoded.npy --applied applied.npy
```

- `requested`: commands before the channel. `decoded`: commands after actual encoding and decoding. `applied`: values actually handed to the downstream controller. All three must describe normalized seven-channel OSC commands in the same units. This test is not a full-body, joint-angle or motor-current contract.
- `f32` requires exact pass-through. `q127` and `q7` preserve ticks 1–120, then encode six arm components with nearest-even rounding of `x * scale`, returning `integer / scale` as float32 (255 or 15 levels). Integer zero has no sign. Gripper bytes never change, including signed zero.
- `checks` compares declared transport to decoded, decoded to applied, and declared transport to applied. `requested_to_*` describes the intended change *plus* any violation; a nonzero count there is not by itself an error. `first` uses one-based ticks and channels. Exit 0 is byte conformity for **these logs**, 1 reports mismatches, 2 indicates unusable evidence or invalid arguments. `physical_score` and `reference` stay null in measurement mode. No input arrays or paths are printed or stored by the checker.

To evaluate physical consequences, use independently verified command and state replays with fixed starting states and a task-specific judge. A mismatched trace or a tied total alone is insufficient.
