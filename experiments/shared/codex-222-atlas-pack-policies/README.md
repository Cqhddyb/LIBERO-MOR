# Same-receiver packing: native policy panel

[Registration](../2026-12-28-codex-222-atlas-pack-policies.md) · [Roster](plan.json) · [Feasibility controls](../codex-221-atlas-shared-receiver/README.md) · [Previous split-goal panel](../codex-191-atlas-low-second-policy/README.md)

**Both panels are complete.** Each policy ran all 74 witnessed requests (58 distinct goal conjunctions). Two requests per policy are included pilots. Thirty-two initial states have matching previous single-object and split-goal tests. The other 42 are additional starts for these policies, not new simulated worlds or evidence of training-set novelty. An unavailable control is not a failure.

## Paired results

[MolmoAct2](card_molmo.json) · [TBD-VLA](card_tbd.json) · [Same-request cells](paired.json)

| Event | MolmoAct2 | TBD-VLA |
|---|---:|---:|
| Strict joint endpoint | 1/74 | 2/74 |
| Tolerant joint endpoint | 1/74 | 2/74 |
| Distinct conjunctions with a strict success | 1/58 | 2/58 |
| Strict for 20 further ticks / observable | 1/1 | 2/2 |
| First pass without extra closes, regrasp or brushing | 0/74 | 1/74 |
| Local placements at the end: zero / one / two | 21 / 52 / 1 | 41 / 31 / 2 |
| First local placement still present at the end / unique leader with follow-up | 52/56 | 33/35 |
| Any later gap in that placement (direct-contact-only gap) | 18 (6) | 10 (5) |
| Extra close / regrasp / light touch / sustained other contact | 60 / 16 / 0 / 18 | 51 / 22 / 2 / 21 |
| Lower-level queries over 41,440 ticks | 4,144 | 3,478 |
| Simulated / control wall / blocked seconds | 2,072 / 3,614.108 / 2,878.257 | 2,072 / 1,651.869 / 930.895 |

Both models often retained a first placement, yet only three requests succeeded for either policy. On the same requests the strict cells were **0 both, 1 MolmoAct2 only, 2 TBD-VLA only, 71 neither**. Tolerant and local dual endpoints yield the same cell counts. These sparse outcomes do not support a ranking. One simultaneous first placement for MolmoAct2 has no unique leader. A temporary gap can be a break in direct contact without losing the predicate. Blocking is already inside wall time. These are lockstep timers, not asynchronous deployment rates.

On the 32 starts with archived controls, the counts passing zero, one or both corresponding single-object tasks were 21/11/0 and 26/6/0, respectively. Both TBD-VLA joint successes were on starts with zero single-task passes. Neither policy has a denominator for success *conditional on passing both single tasks*. The single-task clocks and instructions differ, so the joint results do not isolate a compositional or architectural deficit. The earlier [coverage snapshot](../codex-233-atlas-native-joint-coverage/README.md) and [split-goal start kit](../codex-236-atlas-native-start-kit/README.md) remain separate.

## Pilot checks

The [TBD-VLA pilot](tbd-pilot.json) covers slots 0 and 17 once, not two extra trials. Both were executed and independently replayed. Neither ended strict or tolerant. On slot 0 the fingers first touched a target at tick 336 and confirmed bilateral contact on the porcelain mug at ticks 405 and 548. On slot 17 neither target registered finger contact. Neither case provided a completed first placement to test retention. These are distinct events, not evidence of an architectural limitation.

The two TBD-VLA trials had 94 online calls, 56 simulated seconds and 44.068 measured wall seconds, including 23.863 seconds blocked. A shorter wall duration than simulated time does not imply there was no inference wait. Reset, startup, synthetic checks and CPU replay are excluded.

The [MolmoAct2 pilot](molmo-pilot.json) on the same two starts also passed independent physics replay. Neither trial ended strict or tolerant. On slot 0 the black bowl met its ten-tick placement criterion at tick 242 and stayed placed for all 318 remaining ticks. The fingers never contacted the porcelain mug. On slot 17 there was no confirmed placement. Thus only one of these two trials offered a retention opportunity, even though neither was a joint success. The 112 online calls took 78.334 seconds of the 98.844 seconds of wall time for 56 simulated seconds. These are checks of measurement and execution, not a policy comparison.

## Verify without a model

Run in the repository root with Python 3.10+, NumPy and Pillow:

```sh
python experiments/shared/codex-222-atlas-pack-policies/plan222.py
python -m unittest discover -s experiments/shared/codex-222-atlas-pack-policies
python experiments/shared/codex-222-atlas-pack-policies/card222.py references
python experiments/shared/codex-222-atlas-pack-policies/card222.py tbd
python experiments/shared/codex-222-atlas-pack-policies/card222.py molmo
python experiments/shared/codex-222-atlas-pack-policies/card222.py paired
```

The first command regenerates the panel, including the 30-tick reset history references, both view hashes and the previous request namespace. The tests check the prior 82 feasibility controls and synthetic counterexamples. They do not evaluate either policy. `references` verifies both historical panels and binds six old controls to each of 32 matching starts per policy. The two policy commands report receipt coverage only until all 74 trials for that policy are present. `card222.py paired` requires two complete cards. The first-placement retention denominator requires a unique leader and at least one subsequent observation. The `strict20` denominator separately requires twenty subsequent observations after the first strict joint success.

`python -B -I -S experiments/shared/codex-222-atlas-pack-policies/independent222.py molmo` (also `tbd` and then `paired`) checks the archived tick streams using only the Python standard library. It rejects an incomplete panel. It independently checks the request binding, replay digest, strict, tolerant, local retention, contact/attempt counts, semantic coverage, workspace summaries, clocks and paired endpoint cells. It cannot replay the underlying motion or validate the earlier component measurements from these summaries alone. Keep the `references` check above for the component join.

## Score a policy in either placement order

Export the [witnessed tasks](../codex-221-atlas-shared-receiver/README.md#verify-and-export) to a new evaluator-only directory. Each request lasts 560 ticks at 20 Hz. Use the actual generated BDDL, not the earlier split-goal task. The model may see the two cameras, end-effector position and orientation, gripper state and text only. Never send it the task file, witness, subgoal flags or simulator state.

Use `score(scene_id, streams, close_segments)` in [the policy scorer](../../../scripts/vla_diag_atlas_pack_policy.py). See `episode()` in [the native host](run222.py) for a reference implementation. For a new adapter use a separate policy identity and ledger. The registered launcher is restricted to its two pinned workers.

* `streams.atoms` has one character per tick for each of `ap`, `ar`, `bp`, `br`: bit 0 is the native predicate; bit 1 is direct receiver contact. `p` denotes the plate, `r` the requested basket or tray. `streams.fingers` encodes the two finger bits for each body. `streams.collateral` covers both the unrequested plate and the bystander. `close_segments` gives the one-based confirmation ticks of stable gripper closures using the [existing process rules](../../../scripts/vla_diag_atlas_metrics.py).
* `terminal.strict` requires both native goals and no monitored finger contact for the last ten ticks. `tolerant` requires simultaneous goals, released targets and minimal collateral effect. These can disagree in either direction. Light contact is a tag, not an automatic success. `strict20` has its own opportunity count. Do not truncate the episode at first success.
* `placed.ar` and `placed.br` require ten consecutive ticks with the object's own predicate, direct contact and release. `leader` is the earliest such placement, `tie` for simultaneous confirmation or null for neither. `after.observed` counts remaining ticks. Report zero opportunities separately; a last-tick placement has no follow-up. A gap may involve a predicate loss, a support-contact interruption or another finger contact; the flags can overlap. `only_contact` is not evidence of a fall. Neither the witness order nor a fixed mid-episode split is imposed on a policy.
* Synchronous calls occur on ticks 1, 11, ... for MolmoAct2 and 1, 13, ... for TBD-VLA. The latter executes only the first eight actions of its last 12-action chunk. The full and first-strict clocks include model blocking, exclude reset, warm-up and verification, and are not real-time Pace scores.
