# Ordered alignment / 两条指令，同样的终点，先后有别

This is a **trusted evaluator** kit for an Atlas development track, not a policy package. Python 3.10+, standard library. No simulator, images, actuator tapes or checkpoints are included. Check the ZIP digest against the release before running anything. Extract into a new directory. Supply the **published** SHA-256 of `catalog.json` including its last LF, not a fresh checksum of a potentially edited file.

```sh
PIN=<published-catalog-sha256>
python -B -I -S order.py --pin "$PIN" list
python -B -I -S order.py --pin "$PIN" example
python -B -I -S order.py --pin "$PIN" export 0 0 task-ab
python -B -I -S order.py --pin "$PIN" export 0 1 task-ba
python -B -I -S order.py --pin "$PIN" judge my-record.json
python -B -I -S order.py --pin "$PIN" panel my-panel.json --actor <independent-actor-sha256>
```

**Try `example` first.** These are two separately executed, privileged physical controls. Both align both objects and release them. For each, compare `assigned` with `swapped_diagnostic_only`: only the interpretation changes. Both end checks still pass; the opposite order fails. Do not count the second reading as another experiment. `qualification.csv` lists *all* original requests, not just the released ones. Only `paired` rows are eligible. Blanks mean excluded or event absent; event times start at one.

## Run a participant on a trusted host

1. Freeze a participant digest over model, checkpoint, adapter, permissions and inference configuration, independently of outcomes. Enumerate both requests for every eligible index. Before execution exclusively reserve `order.trial_key(binding, actor)` in a persistent host-owned ledger. This library does **not** implement isolation or storage. Never replay an uncertain attempt. A complete panel requires all designated keys exactly once. Do not use the example as a participant submission.
2. `export` writes `generated.bddl`, `binding.json` and `instruction.txt` into a new directory. Use the generated BDDL and seed only at the host. Pass only the instruction and the agreed observation stream to a policy, never filenames, object IDs, scene metadata, segmentation, reset evidence, rewards, `done`, tool internals or the monitor. Both prompts share the same ordered object list and the same two nominal goals.
3. Reference profile: MuJoCo 3.4.0, robosuite 1.4.1, bddl 1.0.1, NumPy 1.24.3, Python 3.10.22, initial 256² front and wrist RGB via GLFW. Reproduce `run389.scene` from the full repo, including the 30 neutral ticks and measured reset. **Measure and check** `binding.screen` (both RGBs, mask, history, settled state, support, offsets and visibility) before running; a copy of the binding is not evidence. A different renderer, robot or protocol requires its own registration. No silent resampling or tolerance.
4. Keep 560 acknowledged 7-D float32 OSC ticks at 20 Hz in one simulation, even after nominal success. Use one monotonic deadline, 240 s from before first policy observation, across all agents and hand-backs. Each actual action costs one tick; no time reset at 280. Record elapsed `wall_ns` and separately the non-overlapping interval union `wait_ns` blocked on policy/skill replies. Do not add device time to round trips. `wall_minus_sim_ns` may be negative; it is **not** model wait. This is lockstep, not deployment pace.
5. Invoke `order.record(binding, actor, signals=rows, sim_us=measured_sim_us, wall_ns=elapsed, wait_ns=wait)` and save one JSON object per trial, or a JSON array for `panel`. `sim_us` must be 28000000, measured separately. Independent action replay, state and command hashes, raw replies, camera and grant records remain the organizer’s responsibility. This checker tests consistency; **it does not attest the origin of self-reported measurements**. Missing or expired runs cannot form a complete-panel card.

### Per-step channels (trusted host only)

Use the evaluator’s `run213.Monitor.signals()` after every action. The first 12 integers are `(dx,dy,dz,tilt)` for A, B, C in fixed BDDL order, in micrometres relative to settled body origins and millidegrees change of gravity in the body frame. Columns 12–15 (zero-based) are robot contact bit mask, two finger bits per body, original-support mask, and the two nominal goal bits. The first bit refers to A; positions and contacts are sampled at control frequency, not every integrator substep. The signed gaps are measured `x_C(0)-x_j(0)`.

The first object must make at least 1 mm signed contact progress and close a supported, released 20-tick alignment before second contact or displacement beyond 10 mm. It must keep its alignment and support with no renewed contact. `lost_first` remains true after recovery. `ordered` tests precedence only. `strict` additionally requires both pushes, the final 20-tick unassisted window, no reference touch, and the physical safety limits. `low_impact` relaxes only the reference contact count to two ticks. Alignment tests both current and original reference depth and lateral drift within 20 mm. Height deviations of the two sliders are capped at 5 mm, 3D reference drift at 10 mm and tilt changes at 10 degrees. `nominal20` and `relation20` are controls, not acceptance criteria. See `score` in the bundled module for exact integer boundaries.
