# Codex 063 · Pi0.5 four-suite full-process robustness

This is the larger paired follow-up to Codex 061.  It keeps one clean control
per LIBERO suite and adds five perturbation families on the same task/seed
cell:

- visual: `motion_blur`;
- language: `paraphrase`;
- proprioception: `proprio_sensor_noise`;
- action execution: `action_delay`;
- environment: `object_dynamics`.

The frozen denominator is **4 clean + 20 perturbed = 24 rollouts**.  This is a
separate extension experiment; it cannot rewrite the frozen P0 tables.

The evaluator reports success as observed.  Independent strict/strict20,
relaxed and weak states remain `not_recorded` unless an independent checker
provides them.  `NC`, `not_run` and `invalid` are never converted to zero, and
CPU/no-render replay is required before this extension can be called admitted.

## Verification

```powershell
python experiments/shared/codex-063-v2-pi05-multisuite-full-process/build_subset.py
python experiments/shared/codex-063-v2-pi05-multisuite-full-process/build_subset.py `
  --verify experiments/shared/codex-063-v2-pi05-multisuite-full-process/subset.json
python -m unittest discover `
  -s experiments/shared/codex-063-v2-pi05-multisuite-full-process `
  -p "test_*.py" -v
```

`run_pilot.sh` uses a real public OpenPI Pi0.5 checkpoint and refuses to
overwrite any receipt.  It does not alter the original P0 denominator.


## Runtime dependency boundary

Pi0.5's OpenPI checkout imports the pinned LeRobot package. On a machine where
LeRobot is not installed into `OPENPI_PYTHON`, set `LEROBOT_ROOT` to a checkout
whose `lerobot/` directory matches the OpenPI lock revision; the launcher adds
it only to the isolated evaluation `PYTHONPATH`. `OPENPI_DATA_HOME` must also
contain the PaliGemma tokenizer cache or an equivalent approved local cache.
The launcher refuses a missing `LEROBOT_ROOT/lerobot` instead of silently
producing invalid rows.

## Admitted evidence

The first real-weight full-process cell was admitted after a CPU/no-render replay
on `5090-15`.  The evidence bundle is checked in under
`evidence/2026-12-26-5090-15-retry1/` and contains the rollout rows, replay
receipt, aggregation, checkpoint provenance, and an admission receipt.

- frozen denominator: **4 clean + 20 perturbed = 24**;
- execution-valid rows: **24 / 24**;
- observed success: **24 / 24** (this is not a strict benchmark score);
- CPU/no-render replay: **24 / 24**, `mismatch_count=0`,
  `terminal_state_exact=true`, `success_exact=true`;
- source-manifest SHA-256: `ce107f07ee20755d3e05bf27b9b7dcbd066fa3dc6339e11c3067f5fc79f86173`;
- independent `strict`, `strict20`, `relaxed`, and `weak` fields remain
  `not_recorded`, so this evidence is not a complete Diagnostic Card;
- the score boundary remains `physical_trials=0`,
  `model_scores=0`, `official_score_imported=false`.

`replay_cpu.py` now normalizes text-artifact line endings and installs a temporary
CPU/no-render robosuite macro overlay instead of editing the simulator checkout.
This avoids an eager EGL import on installations whose private robosuite macros
force GPU rendering, while leaving physics and recorded actions untouched.
