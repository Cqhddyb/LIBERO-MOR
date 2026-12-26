# Codex 076 · Multi-suite benchmark registry

This package creates the first single, fail-closed registry for the benchmark
scope beyond the frozen LIBERO core. It joins four *different evidence states*
without conflating them:

- the 20-task / 560-episode four-suite LIBERO core;
- the 42-task RoboDojo candidate catalog;
- the RoboTwin diverse-10 scene/observation smoke (9 initialized, 1 blocked);
- the RoboRSIBench/ASPIRE tri-protocol RUA smoke plan.

The registry is not a leaderboard and does not claim that a scene initialization
or a planned RUA row is a policy success. Non-LIBERO rows remain
`score_eligible=false` until an observation/action contract, host-owned
perturbations, independent physical checker, and CPU/no-render replay are
attached.

## Build and verify

```powershell
python experiments/shared/codex-076-multisuite-benchmark-registry/multisuite_registry.py `
  --out artifacts/benchmark/multisuite_registry_v1.json
```

The output records every source file's SHA-256, suite/task counts, current
admission status, blocked tasks and the zero-score boundary. It deliberately
leaves `EXPERIMENT_PLAN.md` unchanged.
