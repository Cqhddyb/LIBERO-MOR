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
