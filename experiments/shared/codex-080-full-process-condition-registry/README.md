# Codex 080 · full-process condition registry

This experiment unifies the perturbation vocabulary across native LIBERO,
language-generalization extensions, RoboTwin/WAM and RoboRSIBench/RUA.

It explicitly covers the complete execution path:

```text
observation → language → proprioception → execution → world → action output
```

Every condition is required to be hidden from the policy, paired with a same
task/seed clean reference, and accompanied by condition, trajectory, checker,
manifest and replay hashes.  The registry distinguishes 22 conditions already
admitted by existing contracts from 4 planned extensions (`world intervention`,
`OOD unseen object`, `early release`, and `stale action`).

This is a score-free contract.  It does not change `EXPERIMENT_PLAN.md`, frozen
LIBERO denominators, or sealed `libero_object` tasks 7--9.

## Generate and verify

```powershell
python experiments/shared/codex-080-full-process-condition-registry/condition_registry.py `
  --out artifacts/benchmark/full_process_condition_registry_v1.json

python -m unittest discover `
  -s experiments/shared/codex-080-full-process-condition-registry `
  -p "test_*.py" -v
```
