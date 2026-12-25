# Codex 036: RoboRSIBench ASPIRE interoperability for VLA-Diag RUA

This experiment reuses the mature RoboRSIBench ASPIRE policy boundary while
keeping VLA-Diag's physical host, denominator, and independent replay in
charge. It is an interoperability layer, not an official RoboRSIBench score
adapter.

## What is reused

- `Policy(BasePolicy)` as the external policy entrypoint;
- Playground and Exam lifecycle separation;
- host-authorized observation keys and atomic permission failure;
- bounded action/planning receipts;
- separate gateway and policy model-usage ledgers;
- the documented `plan`, `run`, and `inspect` command shape for package smoke
  and transfer planning.

## What is not reused

- ASPIRE or BEHAVIOR-1K task success rates;
- third-party simulator or scorer state;
- automatic startup or mutation of SAM3 / Contact-GraspNet services;
- arbitrary generated code execution inside the VLA-Diag host;
- any result in the native VLA leaderboard.

## Run-plan generation

The runner only emits commands. It does not execute the external policy or
start services:

```powershell
python scripts/vla_diag_aspire_run.py --contract

python scripts/vla_diag_aspire_run.py --plan `
  --policy C:\path\to\policy\aspire `
  --scene supermarket `
  --target A1 `
  --runtime-launcher C:\path\to\roboevolve-python.ps1 `
  --output C:\path\to\runs `
  --out experiments/shared/codex-036-rua-aspire-interop/run_plan.json
```

The generated commands correspond to the documented ASPIRE package flow:

```text
roborsibench plan --protocol direct --scene supermarket --target A1
roborsibench run --protocol direct --scene supermarket --target A1 --policy ... --runtime-launcher ... --output ...
roborsibench inspect .../direct/supermarket
```

The output directory must be outside the policy directory. The evaluator must
manually start and health-check the required services before any physical
pilot.

## Physical pilot admission

The only object admitted as a RUA capability result is a
`vla-diag-rua-aspire-pilot-v1` receipt built from:

1. a verified Codex 033 ASPIRE package manifest;
2. a passed external worker IPC receipt;
3. passed manual service-health evidence for both required services;
4. an Exam trace with an agent declaration;
5. a non-sealed LIBERO task and seed;
6. a host-owned independent Check;
7. a strict replay digest.

The resulting card is stored in a separate RUA table and reports strict,
strict20, relaxed, recovery, other-run3, wall-clock wait and model/service
usage. It does not update the native VLA denominator.

## Tests

```powershell
python -m unittest discover `
  -s experiments/shared/codex-036-rua-aspire-interop `
  -p "test_*.py" -v
```

All current tests are synthetic contract tests. They add no physical trial and
do not imply that the official policy tree or third-party services are locally
available.
