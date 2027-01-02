# Does one command preserve a ten-tick takeover?

This is a **known-skill interface calibration**. It does not train a new agent, add leaderboard requests or fill the empty loaded-switch denominator of the [crossed controller](../codex-478-rua-crossed-carry/README.md). The calibrated participant intentionally knows the eight demonstrations on its own two starts, `475-00` and `475-03`. The exact instruction selects a demonstration, not a model prediction.

All three paths start with the same skill: store the six motion channels in binary16 and expand to binary32, preserving the original gripper bytes. Each submitted command is seven binary32 values. There is no full-precision comparison arm, so this cannot measure a precision effect. The [registration](release.json) pins the common bank, command sequences, takeover block and gripper before any new execution. The [participant](fixture480.py) is a source template, not a self-contained skill library. Original actions are private.

| Path | First 140 ticks | Ticks 140–149 (zero based) | Remaining 130 ticks |
|---|---|---|---|
| Direct | Direct | Direct, original sequence | Direct |
| Hybrid | Skill, 14 grants | Direct, original sequence | Direct |
| Endpoint | Skill, 14 grants | Direct, repeat six motion values from tick 149; gripper schedule intact | Direct |

A last **increment** is not a final absolute pose. The endpoint path applies that increment ten times. The first contrast checks the writer alone. The second checks time structure at the switch, keeping all other commands fixed. All paths use the [same public runtime](../codex-477-rua-carry-entry/README.md), 20 Hz, 280 ticks, a 120 s lockstep cap, and one capture per camera per decision. Each route receives a separate actual execution and independent no-image replay.

[Recount](audit480.py) first verifies the two delivery contrasts with the [matched comparator](../codex-479-rua-matched-delivery/README.md). The input to the changed block belongs to the shared prefix. Its effects do not. A loaded opportunity requires target contact with both fingers, height above 10 mm and no original support at the end of the preceding tick on both paths. The [ten-tick check](../../../scripts/vla_diag_rua_load_window.py) distinguishes loss while high from returning to support. The [task judge](../../../scripts/vla_diag_atlas_relational_carry.py) separately checks staying at the waypoint for 20 ticks, returning while high, lowering, withdrawal and safety. A high final region score is not evidence of a successful carry.

The offline tests use Python 3.10+ and NumPy. They do not launch policies or simulation.

```sh
python -B -I experiments/shared/codex-480-rua-loaded-carry-fidelity/test480.py
```
