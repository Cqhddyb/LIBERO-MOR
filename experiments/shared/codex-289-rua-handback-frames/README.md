# Did reading the camera change what the robot did?

[Registration](../2026-12-30-codex-289-rua-handback-frames.md) · [Receipt summary](card.json) · [Original trajectories](../codex-285-rua-physical-tools/README.md) · [Prefix audit](../codex-288-rua-handback-window/README.md)

**All 300 exchanged split tapes reproduced the complete physical record with two extra observation points.** The worker was not called. These are instrumented replays of 300 archived branches, **not** new robot trials or evidence that camera reads are free in wall time.

| Split | Starts | Tapes | Verified control ticks | Two-camera samples | Matched double reads |
|---|---:|---:|---:|---:|---:|
| Development | 4 | 8 | 4,480 | 16 | 16 |
| Transfer | 146 | 292 | 163,520 | 584 | 584 |

Each initial state supplies two measured split placements. Use exactly the original continuous action stream for that branch. Sample after tick 220 (the last first-segment close command, not proof of a grasp) and tick 280 (first hand-back). At 20 Hz the early view is three simulated seconds old at hand-back. **No image from the subsequent transfer is used.** Verify the robot state before, between and after two software sensor reads, both front and wrist byte streams, all 560 simulated states, contact and predicate events, gripper commands, timing and the full and prefix action digests. Each timestamp is bound to the specific tape, not just the reset name. The two branches gave different front and wrist bytes at each time for all starts. A pixel difference need not reveal the relevant object.

From the repository root, `python -B -I -S experiments/shared/codex-289-rua-handback-frames/audit289.py` validates the public commitments against the archived actions and states **by digest**. Re-establishing the raw physical evidence requires the respective private images and tapes. No measured RGB or command arrays are published. This check does not measure GPU rendering speed, a real robot, or deployment timing.
