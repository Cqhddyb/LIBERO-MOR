# Does a policy get the same part right across workspaces?

[Protocol](../2026-12-29-codex-244-atlas-joint-breadth.md) · [Builder](card244.py) · [Standalone evaluator](../../../scripts/vla_diag_atlas_joint_breadth.py) · [Independent recount](independent244.py) · [Pilot](pilot.json)

Imagine that the instruction is to put A on a plate and B in a tray. A policy that places only A in the kitchen and only B in the study has made progress in both rooms. But **neither placement replicated**. Keep this separate from a policy that can place A reliably, and separate both from joint success. Match the actual object, receiver and spatial relation, not the letter assigned to the object.

## Build a kit and evaluate another policy

Use Python 3.10+ with the standard library for assembly and scoring. For an actual run you still need the simulator, assets, checkpoints, policy adapter, and an independent evaluator. The export contains generated BDDL, initial input and controller-witness commitments, a verifier and scorer. Keep it entirely outside the policy process. The model gets only authorized sensor inputs and the instruction.

```sh
D=experiments/shared/codex-244-atlas-joint-breadth
python -B -I -S "$D/card244.py" pilot --out pilot.zip
python -m zipfile -e pilot.zip sample
cd sample
PIN=59bed3989ec348358b10009cdf1237e2ebcd8dca70f45ee5b795c8129cd3a654
python -B -I -S kit/verify_native.py kit --pin "$PIN"
```

Check the SHA-256 of the downloaded ZIP against the published value **before** extracting and running any code. The 14-request pilot ZIP is `499a7bc69b3c4707daed0660dda416c3564001388e4d04d6baaf69acfed6991b`. Verifying a kit does not evaluate a policy. No output is overwritten.

1. Run the [native admission protocol](../codex-236-atlas-native-start-kit/README.md#host-integration) separately for each request, even for different instructions at the same physical start. Compare `verify_native.capture` of **measured** inputs against `admit` before the first call. This includes the BDDL bytes, seed, 30-step state trace, final reset state and both original 256×256 RGB views. Record the checkpoint and adapter separately and keep them fixed. Do not send the evaluator's record or the state to the model.
2. Record all 560 ticks at 20 Hz in lockstep, even after an early success. Create one JSON array of `{request, actual, atoms, fingers, impact}` records in any order. `request` is `task.request_id`, not the export ordinal. `actual` is the capture result. `atoms` is the [four 560-digit streams](../codex-242-atlas-destination-triplets/README.md#evaluate-another-policy), each digit = predicate + 2 × direct support + 4 × finger on that target. `p` denotes the plate; `r` the other receiver. `fingers` maps each of the five object instance names (append `_1` to the object name) to a 560-character string: 1 if either finger touches it, 0 otherwise.
3. `impact` maps each non-target, non-requested-receiver instance to `{contacts, max_mm, max_deg}`. Include the unused plate on shared-receiver tasks. `contacts` is the 560-bit string for monitored robot contact; count simultaneous touches by their **union**. Report the largest translation in millimetres and rotation in degrees from handover. Preserve replay logs and verify physics separately. The portable evaluator checks consistency, not the honesty of the instruments.
4. Store the measurement ledger **outside** `kit/`. No simulator, model, inference or network is invoked by this command:

```sh
python -B -I -S vla_diag_atlas_joint_breadth.py kit --pin "$PIN" --ledger measured.json
```

## Read the card

* `strict`: both predicates hold and there is no monitored finger contact throughout the last ten ticks. `tolerant`: both hold and both targets are released throughout those ticks, with at most two collateral contact ticks overall and no bystander exceeding 10 mm or 10°. These are **not nested**. An earlier large collision can invalidate a tolerant result even after a strict finish.
* Local placement means ten consecutive ticks of the requested predicate **and** direct support with no finger on that target. `any_ever` and `any_final` ask whether at least one placement was reached or remains at the end. `lost_all` is the difference, not necessarily continuous loss of the first object. None of these counts is a weak joint success.
* For each measure report requests (`yes/n`), semantic coverage (`at_least_once/unique`), and `semantic_mean`, the exact mean of the within-goal rates giving every distinct conjunction equal weight. `repeated` excludes goals tested on only one workspace. `common_placement.eligible` requires at least two workspaces and a local final placement on **every** tested workspace. `same` counts goals with a shared successful predicate across all of them; `different_only` counts empty intersections. It does not mean every pair of workspaces differed.
* `all`, `split`, `shared` overlap. Do not sum the three cards, reuse the pilot as extra runs, or interpret the eligible group alone as robustness. The catalog is not a training manifest. This is not a claim of zero-shot exposure or a causal test of language understanding.


## Full kit and reference measurements

[Full card](full.json) · [Split inputs](../codex-236-atlas-native-start-kit/README.md) · [Same-receiver inputs and receipts](../codex-222-atlas-pack-policies/README.md)

Use `full` instead of `pilot` in the builder command and a fresh destination. Full ZIP SHA-256 `c57e27eb78c3c885cce2eba517dc3f9f847179d12c3f2c9a37e245b6dacaad50`; full index pin `f66307903341ff6947621b87531cb2efa042abd4cb13c7ce569c5239c13711fc`. The 971 files include all pilot requests exactly once. Verify the score reconstruction with `python -B -I -S experiments/shared/codex-244-atlas-joint-breadth/card244.py full` from the repository root. This parses the BDDL separately, checks both policies against the witness and reset commitments, and compares two counts. It **does not** rerun a policy or the physics.

There are **484 requests, 247 starts, 238 distinct goal conjunctions** on six workspaces with 45 target pairs. Of these starts, 42 have one same-receiver instruction only, 173 have the two split assignments only and 32 have all three. The older design catalog has 680 requests. Six camera exclusions, 84 additional low-workspace assignments and 106 two-bin requests have no admitted native pair here. There is no whole-catalog score. We used the [replacement witness at the original native inputs](../codex-234-atlas-native-reset-witness/README.md) where required; the original failed equality gate still stands. No new rollouts were issued.

| Outcome | MolmoAct2 | TBD-VLA |
|---|---:|---:|
| Strict joint success | 1/484 | 2/484 |
| Strict success, equal weight per distinct goal | 1/238 | 1/238 |
| Tolerant joint success | 1/484 | 2/484 |
| At least one requested placement at some point | 207/484 | 113/484 |
| At least one requested placement in the final window | 195/484 | 98/484 |
| Reached a placement but ended with neither | 12/207 | 15/113 |
| Final placement somewhere, counted by distinct goal | 132/238 | 85/238 |
| Final placement in every tested workspace, repeated goals only | 42/176 | 1/176 |
| Same requested placement replicated across those workspaces | 41/176 | 1/176 |

**The two strict counts differ, but the goal-weighted rates tie.** One model succeeded on a goal tested once. The other succeeded once each on two goals tested twice. Neither completed any repeated conjunction on every tested workspace. All three successes came from same-receiver requests, none from the 410 split requests. Three successes are insufficient for ranking these models.

The partial results tell a different story. Of 176 goals tested across workspaces, MolmoAct2 had a local placement on every tested workspace for 42. In 41 the very same requested placement recurred; in one, the successful placement depended on the workspace. For TBD-VLA only one repeated goal met the all-workspaces condition, with a shared placement. This is a diagnostic of partial progress, **not** a substitute for completing both goals. The split-only subset accounts for 34/160 and 0/160 of these replicated placements, respectively. Both models had at least one final placement on 63 common requests, MolmoAct2 alone on 132, TBD-VLA alone on 35, and neither on 254.
