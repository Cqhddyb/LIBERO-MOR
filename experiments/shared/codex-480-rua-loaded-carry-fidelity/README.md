# Does one command preserve a ten-tick takeover?

**Status: physical run stopped before issuance.** The Direct supervisor reserved its lane and content identities, then the runtime's final memory check refused to launch. No batch was opened and none of the 24 planned tasks ran. The reservations stand. Neither the writer contrast nor the endpoint hypothesis has a result. The independent tool below uses earlier completed experiments only; it does not replace the missing measurements.

## Apply the switch check to your own pair

`compare --switch-window` accepts the same two independently pinned [lift or carry submissions](../codex-479-rua-matched-delivery/README.md) as `compare`. It does not require a fixed skill. Only use `--example` for the published controls.

```sh
python -B -I -S scripts/vla_diag_rua.py compare --switch-window --example --text
python -B -I -S scripts/vla_diag_rua.py compare --switch-window --left LEFT_PLAN LEFT_PIN LEFT_EVIDENCE LEFT_SEAL --right RIGHT_PLAN RIGHT_PIN RIGHT_EVIDENCE RIGHT_SEAL --out new-switches.json --text
```

- One side must actually switch from Skill to Direct; both must be writing Direct now. A pure Direct reference can provide a comparison window without being credited a hand-back. A common switch time counts once per pair, not once per writer.
- Both paths must share the input through this decision and the delivered commands, physical states, contacts and measured signals before it. A decision after divergence is not another matched intervention. An identical action is useful evidence for a writer-only test, not a changed treatment.
- Both sides must be carrying the requested object at the boundary. Follow the **first** exit in the next ten ticks. Leaving while supported or near the table is not high loss. Redelegation and budget expiry censor the pair; even an observed early loss in an incomplete pair is reported separately. No complete opportunities gives `null`, not zero risk.
- JSON lists each boundary, its exclusion reason if any and both windows. `all_boundaries` counts opportunities, not independent requests. `first_matched_per_request` takes the first aligned loaded boundary per request **before** checking for censoring. The 10-tick window covers 0.5 simulated seconds; it does not measure inference deadlines or establish why later behavior differed.

### What the example verifies

With the [441 keep/open controls](../codex-441-rua-grip-fallback/README.md) the two paths switched with the requested object held in all four pairs. Neither lost it on the first tick. The first high losses under opening were 5, 5, 3 and 3 ticks after return, against none while holding. These are four instructions at one start. For [439](../codex-439-rua-loaded-handback/README.md) and both [478 phases](../codex-478-rua-crossed-carry/README.md), no target was held at the switch. The tool reports **n/a** for those loss rates, not 0%. Never pool these examples.

To verify the four output groups together, add `--expect c340489935551235000391ddac1671198805c2130e8d5eb99d4de4f972feb3a2` to the example command. The switch reader and its tests need Python 3.10+ and the standard library only.

```sh
python -B -I -S experiments/shared/codex-480-rua-loaded-carry-fidelity/test_switch480.py
```

## Registered design only (not a measured result)

This is a **known-skill interface calibration**. It does not train a new agent, add leaderboard requests or fill the empty loaded-switch denominator of the [crossed controller](../codex-478-rua-crossed-carry/README.md). The calibrated participant intentionally knows the eight demonstrations on its own two starts, `475-00` and `475-03`. The exact instruction selects a demonstration, not a model prediction.

All three paths start with the same skill: store the six motion channels in binary16 and expand to binary32, preserving the original gripper bytes. Each submitted command is seven binary32 values. There is no full-precision comparison arm, so this cannot measure a precision effect. The [registration](release.json) pins the common bank, command sequences, takeover block and gripper before any new execution. The [participant](fixture480.py) is a source template, not a self-contained skill library. Original actions are private.

| Path | First 140 ticks | Ticks 140–149 (zero based) | Remaining 130 ticks |
|---|---|---|---|
| Direct | Direct | Direct, original sequence | Direct |
| Hybrid | Skill, 14 grants | Direct, original sequence | Direct |
| Endpoint | Skill, 14 grants | Direct, repeat six motion values from tick 149; gripper schedule intact | Direct |

A last **increment** is not a final absolute pose. The endpoint path applies that increment ten times. The first contrast checks the writer alone. The second checks time structure at the switch, keeping all other commands fixed. All paths use the [same public runtime](../codex-477-rua-carry-entry/README.md), 20 Hz, 280 ticks, a 120 s lockstep cap, and one capture per camera per decision. The design requires an actual execution and independent no-image replay for every route.

The [triad scorer](audit480.py) requires all three arms and first verifies the two delivery contrasts with the [matched comparator](../codex-479-rua-matched-delivery/README.md). The input to the changed block belongs to the shared prefix. Its effects do not. A loaded opportunity requires target contact with both fingers, height above 10 mm and no original support at the end of the preceding tick on both paths. The [ten-tick check](../../../scripts/vla_diag_rua_load_window.py) distinguishes loss while high from returning to support. The [task judge](../../../scripts/vla_diag_atlas_relational_carry.py) separately checks staying at the waypoint for 20 ticks, returning while high, lowering, withdrawal and safety. A high final region score is not evidence of a successful carry.

The offline tests use Python 3.10+ and NumPy. They do not launch policies or simulation.

```sh
python -B -I experiments/shared/codex-480-rua-loaded-carry-fidelity/test480.py
```
