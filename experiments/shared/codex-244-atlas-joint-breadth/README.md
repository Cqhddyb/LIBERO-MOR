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
