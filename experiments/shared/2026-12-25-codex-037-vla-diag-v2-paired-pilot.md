# Codex 037: VLA-Diag v2 paired robustness pilot

## Status

`planned`, before any learned-policy rollout.

## Question

Does the v2 full-process manifest execute end to end with a real VLA while
preserving exact clean/perturbed pairing, independent physics checking, and
enough event/timing evidence for a diagnostic card?

This is the first learned-policy rollout on the v2 manifest. It is not a
replacement for the frozen Core-560 battery and does not reuse its denominator.

## Fixed scope

- Manifest: `experiments/shared/vla-diag-v2-robustness/manifest_v2_core.json`
- Manifest raw SHA-256: `aadbc3c9eb2987cc0401952967a65c5d0cb9e3f13e5a80fb160c89d491acb468`
- Model: Pi0.5, one pinned checkpoint selected from the existing H20 cache;
  checkpoint size and SHA-256 will be recorded before rollout.
- Task: `libero_spatial`, task `0`
- Paired cell: `seed_index=0`, `init_state_id=47`
- Perturbation severity: `easy`
- Operators: `motion_blur`, `paraphrase`, `proprio_sensor_noise`,
  `action_delay`, `object_dynamics`
- Conditions: one clean baseline per paired cell plus the five perturbations
  (`6` rollout rows total)
- Host: `H20-96-2`, one explicitly selected idle GPU, no other user's process
  will be stopped or moved.

The exact variant IDs and source-manifest hash are frozen in
`codex-037-v2-paired-pilot/subset.json`. The sealed `libero_object` tasks 7--9
are not in this subset and remain untouched.

## Execution and admission

1. Verify the remote checkout is exactly `origin/v2-dev` at this experiment's
   plan commit.
2. Verify the Pi0.5 checkpoint, OpenPI runtime, LIBERO assets, and CUDA device.
3. Run a single clean/perturbed smoke with `scripts/evaluate_vla.py` and the
   fixed subset, with `condition=paired`, locked `256x256` render, and no
   resume from an unrelated output.
4. Independently replay every valid row in a CPU subprocess and compare the
   terminal state and success checker result. Any mismatch stops the run.
5. Only after the smoke passes, the result is eligible for a later expanded
   model/condition battery. This step itself remains a pilot and is not a
   leaderboard result.

## Required outputs

- raw JSONL episode receipt;
- checkpoint provenance and device route;
- CPU replay receipt with exact row count and mismatch count;
- paired report with strict SR, clean-to-perturbed delta, relaxed/strict20
  fields when available, and wall-clock/inference-wait fields;
- a result appendix to this file with the actual command, hashes, failures and
  denominator.

## Stop conditions

- missing or drifting manifest hash;
- checkpoint or runtime mismatch;
- CUDA device occupied or identity mismatch;
- any sealed-task access;
- invalid `TaskVariant` or non-paired initial state;
- CPU replay discrepancy;
- infrastructure failure that would require silently changing the subset,
  prompt, checkpoint, or denominator.

No result is reported until all required receipts pass. A failed pilot is kept
as a failed experiment, not retried with a different model or subset under the
same experiment ID.
