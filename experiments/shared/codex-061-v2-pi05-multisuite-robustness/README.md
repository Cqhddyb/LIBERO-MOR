# Codex 061 · real Pi0.5 multi-suite paired robustness

This is a new score-free extension of Codex 057.  It keeps the Codex 057
six-row denominator unchanged and evaluates one paired clean/perturbed cell in
each LIBERO task family:

- `libero_spatial`, `libero_object`, `libero_goal`, `libero_10`;
- task `0`, `seed_index=0`, `severity=easy`;
- `motion_blur` and `paraphrase` in every suite;
- one clean control per suite, for **12 expected rows** total.

The subset is generated from the checked-in v2 Core manifest and has its own
versioned `v3` paired-subset schema.  `libero_object` tasks 7--9 remain sealed.
The experiment is separate from the frozen P0 tables and cannot silently
change their denominators.

## Run

```powershell
python experiments/shared/codex-061-v2-pi05-multisuite-robustness/build_subset.py
python -m unittest discover `
  -s experiments/shared/codex-061-v2-pi05-multisuite-robustness `
  -p "test_*.py" -v
```

The remote `run_pilot.sh` uses the public OpenPI JAX `pi05_libero` checkpoint,
then runs CPU/no-render replay before aggregation.  Missing independent
`strict`, `strict20`, `relaxed`, or `weak` states stay `not_recorded`; the
rollout success flag is never promoted to those metrics.
