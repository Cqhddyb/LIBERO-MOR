# Codex 057 real-evidence receipt · H20-96-3 · 2026-12-26

This directory contains the four small receipts copied from the completed
remote run on `H20-96-3`.  The six rollout traces remain on the remote trace
root because they are large; every row and the CPU replay receipt retain their
trace-directory references and hashes.

## Frozen cell

- `libero_spatial`, task `0`, `seed_index=0`, `init_state_id=47`;
- one clean control plus five paired perturbations;
- `motion_blur`, `paraphrase`, `proprio_sensor_noise`, `action_delay`,
  `object_dynamics`;
- source manifest SHA-256:
  `ce107f07ee20755d3e05bf27b9b7dcbd066fa3dc6339e11c3067f5fc79f86173`;
- canonical subset SHA-256:
  `5f93d604e37b0d5229dedc77fa7e3e7ab4b21109e04537b6dad1f269a66b76e5`.

## Independent gates

- six rows present and `execution_valid=true` for all six;
- all six CPU/no-render replay rows pass;
- `mismatch_count=0`;
- `terminal_state_exact=true`;
- `success_exact=true`;
- clean: `1/1` recorded success;
- perturbed: `5/5` recorded success;
- total recorded success: `6/6`.

The rollout evaluator did not emit independent `strict`, `strict20`,
`relaxed`, or `weak` fields.  The aggregation therefore records all four as
`not_recorded`; no strict or relaxed score is imputed from the evaluator's
success flag.  This receipt is admitted as a **real-weight paired robustness
pilot**, not as a full Diagnostic Card or native leaderboard score.

## Artifact hashes

```text
checkpoint_provenance.json  6160b0dd8236578d5eae8aff083bd042cabdbfe84d2de1881d1507fa2c64d9c8
paired_results.jsonl        8188f3151ddd6890ee55124f518ec954b4bf72928025048baf667f3452aa0f62
cpu_replay.json             0f11f6ed6a08ab535efeca22c9db02affc5ca4b0914b25750ce2c92bcdebadc0
aggregation.json            0500c4602a752dd762c7741ac9a8f3ffbb997c69807ffbdb16e3e08177106350
aggregation_sha256          0f224e7f74e9e328f206eee95e865da95648fcc5c2e7833de3bbf9ca30de4e8b
checkpoint_digest           d9104dfdea46eca2fadf05ec7fc478b19d39b19aa8dfda0e6adedcd6d6b6efac
openpi_revision             215abfb217dbac7d5f1273282331b9b1866c0479
```

The local verifier reran the aggregation from these copied files and produced
the same `aggregation_sha256` as the remote receipt.
