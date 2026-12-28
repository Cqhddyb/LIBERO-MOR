# After placing one object, what happens to the other?

[Registration](../2026-12-29-codex-241-atlas-second-target.md) · [Standalone reader](../../../scripts/vla_diag_second_target.py) · [Native source](../codex-222-atlas-pack-policies/README.md) · [Wiring check](pilot.json)

A robot that releases one object on the last tick has no remaining opportunity to touch another. A robot may also have touched both **before** the first release. Keep those cases separate. This is a diagnostic of observed events, not a test of intention, planning, memory or grasp stability. It does not force a particular order, create a hand-back, or replace a task's success judge.

## Try your own trace

Python 3.10+, standard library only. Run from the checkout or copy the single reader file. Use a fresh example filename.

```sh
V=scripts/vla_diag_second_target.py
python -B -I -S "$V" --example > example-targets.json
python -B -I -S "$V" --score example-targets.json
```

The synthetic cup is confirmed on tick 14. The bowl has three consecutive samples of bilateral contact later but is not confirmed placed (`bilateral3_only`). Neither a lift nor a physical success follows from this signal.

1. Register two different requested object identities, their destinations and the full horizon **before** execution. The evaluator, never the agent, writes one sample per control tick for each target. Preserve ticks with no contact. A missing sample is not a zero.
2. Use `schema: atlas-second-target-v1`, integer `ticks` and a `targets` map keyed by the two object names. Each value has two strings of `ticks` digits (0–3). For `goal`, bit 0 is the requested predicate and bit 1 is direct support contact with its destination. For `fingers` the two bits are left and right finger contact with this specific object. Record both for every tick. This tool checks syntax and timing, not the authenticity of observations.
3. `first` is the one-based end of the first ten consecutive samples with `goal=3` and `fingers=0`. `end` uses the last ten samples independently. A tie or no placement has no ordered follow-up. A unique leader at tick *t* leaves exactly `ticks - t` later observations. At zero remaining ticks the later-contact fields and stage are null. The second confirmation uses the original trace: a ten-tick window can start before or at *t* and end later (`straddles_boundary`). A **post** bilateral run needs all three samples strictly after *t*.
4. Among observed follow-ups the stages are mutually exclusive: `placed` (other object confirmed later, even without observed contact), `bilateral3_only` (three consecutive bilateral samples but no confirmation), `touch_only` (other contact but no such run or confirmation), `no_touch` (neither contact nor confirmation after *t*). `touched_by_boundary`, `touched_after` and `never_touched` distinguish timing independently of these stages. A second confirmation can be followed by loss. Look at both final flags and the independent strict endpoint.

## Recount registered requests

```sh
D=experiments/shared/codex-241-atlas-second-target
python -B -I -S -m unittest discover -s "$D"
python -B -I -S "$D/card241.py" pilot
```

The [tick-by-tick checker](independent241.py) independently reconstructs the two confirmation windows and after-boundary contacts. The pilot reuses requests 0 and 17 per policy and has **no** pair where both policies have 280 ticks left after a unique first confirmation. It tests wiring only. The full reader refuses incomplete source panels.

`at_least_ten` requires enough time for one fresh ten-tick window. The longer diagnostic needs 280 remaining ticks, the length of a previous single-object episode. Neither guarantees reachability from the changed state. Only requests with the same first object and at least 280 ticks left on **both** traces enter the paired comparison. The two models' post-placement states are not identical, and these selected groups cannot support a causal claim. This analysis was designed after one policy's aggregate results were known.
