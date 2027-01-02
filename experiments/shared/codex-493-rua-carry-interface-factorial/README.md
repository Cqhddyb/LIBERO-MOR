# Carry interface check: did the adapter preserve the command stream?

Compare two **separately captured**, unpadded files from your own simulator. Save each as raw little-endian `float32[T,7]`, in the same normalized OSC coordinate frame, after any intentional representation conversion and before actuation. No NumPy or accelerator is required for the comparison. Never send the deliberately degraded controls to hardware.

```sh
python -B -I -S scripts/vla_diag_rua_wire_check.py sent.bin received.bin --first 125 --stop 195 --width 10 --require-native
python -B -I -S experiments/shared/codex-493-rua-carry-interface-factorial/wire493.py
```

- The first command checks **all bytes of both streams**, including the gripper, signed zero and commands outside the zero-based `[125,195)` window. Use your own complete window and number of ticks per block. `--require-native` exits nonzero on any mismatch. Unequal lengths, NaNs, out-of-range commands, incomplete windows and comparing a file to itself are invalid inputs, not weak successes.
- `bit_exact` is independent of `consistent_with`. A constant stream of zeros is byte-exact but cannot distinguish any of the four interfaces. `none` means no registered explanation matched, not that some particular implementation is at fault. `first_difference` is `[zero-based tick, zero-based channel]`; `off_target_changes` also counts changes outside the window.
- The second command verifies the public [projection](wire.json) against the original command commitments, and recomputes the [summary](wire-summary.json). It does not recover private commands, prove hardware provenance or resimulate trajectories.

## What the interface can hide

For the 16 qualified [475](../codex-475-atlas-relational-carry/README.md) demonstrations, compare their archived commands with three in-memory controls over the horizontal carry. Each row below uses the **same** 16 requests at four physical starts. Each has 2,240 initially nonzero scalars (16 × 70 × XY), not 2,240 independent trials. All other channels and times are byte-identical. These controls do not change the original physical grades.

| XY transport | Nonzero → zero | Changed sign (excluding zero) | Max absolute within-block partial sum error | Max absolute complete block sum error |
|---|---:|---:|---:|---:|
| Native, no edits | 0 | 0 | 0 | 0 |
| 255 levels per tick | 648 | 0 | 0.02558 | 0.02420 |
| One mean per ten ticks | 0 | 454 | 0.64086 | 0.0000001491 |
| Mean then 255 levels | 670 | 266 | 0.63721 | 0.03922 |

Errors are per-axis sums of normalized OSC increments, **not distances**. Replacing the ten ticks by their mean preserved block totals to rounding precision but reversed some individual corrections in every request. A block-total test would overlook this. Quantization erased 648 of 2,240 entries, which need not imply large motion errors. The four simulated formats were distinguishable for all 16 original streams. All 64 truncated controls were rejected; flipping just the final gripper sign in each original gave 16/16 off-target mismatches.

The [pre-registration and run log](../2027-01-02-codex-493-rua-carry-interface-factorial.md) tracks physical admission separately. No physical grade follows from a wire match.

## Physical follow-up: all four conditions passed, not all motions were equal

The memory gate initially refused startup **before reservation**. The later admission used the same thresholds and the same 48 still-unissued action identities. Each was physically executed once and independently replayed once in another process (13,440 ticks per pass). The 16 native controls are the original runs, not reruns. This is a fixed geometric skill, not a model leaderboard.

| Condition | Strict | Tolerant | Nominal last 20 | Forward peak change vs own native, mm | Longest dwell, ticks |
|---|---:|---:|---:|---:|---:|
| Native | 16/16 | 16/16 | 16/16 | 0 | 33 |
| 255 levels | 16/16 | 16/16 | 16/16 | −0.208 to +0.420 | 33 |
| Ten-tick mean | 16/16 | 16/16 | 16/16 | −2.741 to −1.640 | 33 |
| Mean then 255 levels | 16/16 | 16/16 | 16/16 | −3.090 to −1.512 | 33–34 |

Averaging changed peak displacement in the same direction for all 16 requests, without losing the required dwell or producing a high loss or corridor violation. The task accepts 65–95 mm for at least 20 consecutive ticks; the shortest peak here was 78.529 mm. **Equal binary scores do not certify a transparent interface.** Conversely, neither a sign change nor a changed trajectory establishes a task failure. Do not infer that a different controller, action space, disturbance or adapter is safe.

[Evidence projection](evidence.json.gz) · [per-request results](summary.json) · [physical registration](plan.json). To verify the matched controls, replays, paired gains and losses, two interval judges, and set recount with the standard library:

```sh
python -B -I -S experiments/shared/codex-493-rua-carry-interface-factorial/read493.py --expect 8653e24293b470ae4fd86fb0dae92f50d38bcbf1f41efa48ebd197cffc8c6881
```
