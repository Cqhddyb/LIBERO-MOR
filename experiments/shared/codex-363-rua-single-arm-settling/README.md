# One ASPIRE trajectory is not one control tick

[Registration](../2026-12-31-codex-363-rua-single-arm-settling.md) · [Worker / host](worker363.py) · [Native replay](bench363.py) · [Receipt](receipt.json) · [Earlier dual-endpoint check](../codex-359-rua-aspire-wire/README.md)

**单臂七轴已经到位，不代表两个指端已经到位。** 在一个预先指定的小动作里，官方 `execute_trajectory` 返回 `ok`，但每个指端仍离目标约 32.55 mm。命令原样送达，差异出现在执行后。这里不是物体任务，不能把这次 `ok` 当作自主完成声明，更不能按任务错判计分。

## Four diagnostic cases, not a success rate

A real unmodified ASPIRE Worker used `get_robot_state` and `execute_trajectory` in four separate Exam processes; the coding responses were fixed. One ordinary primary arm, seven rotary joints followed by two opposed fingers. No second robot, hand-joint workaround, camera, model request, skill, grasp, contact or task score. The simple gravity-free 20 Hz MuJoCo servo fixture is not LIBERO's OSC controller. Its numeric errors do not predict a Panda's or another robot's errors.

| Case | Planned → charged ticks | Time in sim | Tool return | Max arm error (rad) | Max finger error (mm) | Both within tolerance |
|---|---:|---:|---|---:|---:|---|
| Small arm step, fully open | 1 → 1 | 0.05 s | OK | 0.002813 | 32.547 | No |
| Reach, 40 ticks available | 1 → 11 | 0.55 s | OK | 0.008390 | 0.704 | Yes |
| Same reach, one tick available | 1 → 1 | 0.05 s | Truncated | 0.159387 | 25.547 | No |
| Four waypoints, changing opening | 4 → 13 | 0.65 s | OK | 0.008894 | 0.668 | Yes |

The two reaches have an identical initial state, command and measured first state. Ten additional holds in one case and none in the other explain the difference in available settling time. The budget cut is real, not an extra free action. In `sequence`, one RPC carries four ticks. Across the fixture **seven planned ticks became 26 charged ticks** in 23 action RPCs. The worker and host agree on all four totals. This is not inference latency or a wall-clock speedup.

At plugin revision `1feec5938202779c61056ae4b218a8b5d1ae3679`, `policy/aspire/aspire_runtime/motion.py`, `Control.execute_trajectory` checks the final **arm** positions and can repeat the final target. We separately check both fingers, taking max absolute error over the two signed positions, not their average. Thresholds registered before execution: 0.01 rad (arm), 0.001 m (fingers). An interface completion, a transfer of control, a settled robot, and success on a task are four different observations.

## Verify

The offline reader needs only Python 3.12 or 3.14 and the repo. The second command additionally needs MuJoCo 4.1.0 (tested on Windows, CPython 3.14), no renderer or GPU. It constructs a fresh servo and drives the prefix from registered targets, not received values, then the repeated final setpoint. It requires exact agreement on all 26 ticks and four initial states (q, v, tip pose, opening, simulation time). This checks the native path with the same physics model; it is not an independently implemented physics engine.

```sh
D=experiments/shared/codex-363-rua-single-arm-settling
S=7791fd0b17c1970f981b7bfb676e9f59de5be19b8f657534e8612f08d35ec4a0
python -B -I -S "$D/bench363.py" verify "$D/receipt.json" "$S"
python -B -I "$D/bench363.py" replay "$D/receipt.json" "$S"
python -B -I -S -m unittest discover -s "$D"
```

For the IPC-only dry check, use the [359 source and environment pins](../codex-359-rua-aspire-wire/README.md) and `python -B "$D/worker363.py" --checkout /path/to/RoboRSIBench`. Without physics arguments this runs the official Worker on a stub, **does not issue a physical probe** and cannot save a receipt. For a new, independently registered replication, the organizer must additionally bind `--physics-python`, a fresh `--out` directory and `--grant` equal to the inspected plan digest. Never retry an uncertain dispatch or recycle our four keys. `worker363.py` changes only the **local socket harness** allowlist to expose the new public kinematic fields, not the upstream worker or any 044 policy permissions. The receipt does not have 044 authority and is not an input to the 355 score bridge.
