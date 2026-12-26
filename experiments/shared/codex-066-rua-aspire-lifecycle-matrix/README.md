# Codex 066 · ASPIRE lifecycle matrix for the RUA track

This package turns the public RoboRSIBench/ASPIRE lifecycle into a **scored-run
schedule** for VLA-Diag without treating ASPIRE's own `done()` or official score
as our benchmark result.

## Decision

The ASPIRE interface is useful and should be the RUA ingress for our benchmark:

- `Policy(BasePolicy)` is the external policy entry point;
- the documented `plan → run → inspect` lifecycle supplies reproducible run
  provenance;
- Playground is a development/skill-construction phase and is never scored;
- Direct Exam and Transfer Exam are candidate scored phases, but only after the
  VLA-Diag independent checker and CPU/no-render replay pass;
- service health, model usage, frozen skill manifests and downstream skill reads
  are retained as evidence;
- ASPIRE's official success flag and score remain outside the VLA-Diag native
  denominator.

The public integration page is the source document, and the ASPIRE upstream is
pinned to `fa00f0ef2bc1d91d594b9aa502c22133c9f538f7`.  The existing Codex 049,
051, 058, 060, 062 and 064 packages implement the surrounding preflight, host
IPC, card bridge, runner binding and evidence gate.  Codex 066 adds the missing
experiment-level matrix so we do not mix Playground, Direct Exam and Transfer
Exam rows or accidentally count a development run.

## Matrix produced

For each scene/target/seed/condition the compiler emits:

1. `playground/direct`: reset and skill writes allowed; evidence only;
2. `exam/direct`: reset and skill writes forbidden; requires strict,
   strict20, relaxed, weak-success, timing, independent Check and replay;
3. `exam/transfer`: the same admission requirements plus an explicit source
   Exam dependency.

The condition label is owned by VLA-Diag.  This lets us wrap the same ASPIRE
policy with visual, language, proprioceptive, action, environment and OOD
conditions while retaining a common RUA lifecycle.

## Run the score-free compiler

```powershell
python experiments/shared/codex-066-rua-aspire-lifecycle-matrix/aspire_lifecycle_matrix.py `
  --scene supermarket --target A1 --seeds 0 1 `
  --conditions clean motion_blur action_delay `
  --out artifacts/rua/codex-066/aspire_matrix.json
```

Run tests:

```powershell
python -m unittest discover `
  -s experiments/shared/codex-066-rua-aspire-lifecycle-matrix `
  -p "test_*.py" -v
```

This commit creates no physical trial and no model score.  A real run still
requires a trusted RoboRSIBench checkout, the two documented perception
services, a host environment, an independent VLA-Diag checker and CPU replay.
