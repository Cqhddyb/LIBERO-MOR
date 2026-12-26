# Codex 073 · RoboRSIBench ASPIRE CLI adapter

This package is the first concrete bridge from the public RoboRSIBench ASPIRE
interface to the VLA-Diag RUA evaluation. It uses the documented outer
lifecycle:

```text
roborsibench plan -> roborsibench run -> roborsibench inspect
```

and supports the two RUA protocols already admitted by Codex 070–072:
`direct` and `transfer`.

## What this gives us

- exact, shell-free command construction for the official CLI;
- a fresh output-root and path-safety gate;
- mandatory Codex 049 policy preflight before a real run;
- a score-free receipt with command hashes, process status and artifact hashes;
- inventory of `plan.json`, `model-usage.json`, the frozen manifest and run traces;
- a fail-closed guard for `libero_object` tasks 7–9;
- an explicit boundary: RoboRSIBench declarations and official scores are
  evidence only, never VLA-Diag success labels.

The adapter does **not** start GPU services, import third-party policy code, or
run a simulator in its tests. The first real run still needs a policy bundle
containing `policy.py`, `upstream/`, `aspire_runtime/`, `prompts/` and
`ports.json`, plus the independently recorded service-health receipt.

## Dry-run (works without the third-party checkout)

```powershell
python experiments/shared/codex-073-rua-roborsibench-aspire-cli-adapter/roborsibench_aspire_cli.py `
  --protocol direct `
  --scene supermarket `
  --target A1 `
  --policy-root C:\path\to\policy\aspire `
  --output-root C:\path\to\runs\codex-073-a1 `
  --dry-run `
  --out artifacts\rua\codex-073\dry-run.json
```

## Real run (only after preflight)

```powershell
python experiments/shared/codex-049-rua-aspire-policy-preflight/aspire_policy_preflight.py `
  --policy-root C:\path\to\policy\aspire `
  --output artifacts\rua\codex-073\preflight.json

python experiments/shared/codex-073-rua-roborsibench-aspire-cli-adapter/roborsibench_aspire_cli.py `
  --protocol direct `
  --scene supermarket `
  --target A1 `
  --policy-root C:\path\to\policy\aspire `
  --runtime-launcher C:\path\to\roboevolve-python.sh `
  --output-root C:\path\to\runs\codex-073-a1 `
  --preflight-receipt artifacts\rua\codex-073\preflight.json `
  --out artifacts\rua\codex-073\direct-a1.json
```

A `ready_for_evidence_gate` receipt only means that the CLI run produced the
minimum run artifacts. It is not a VLA-Diag score. The next step is to feed the
phase-specific artifacts into Codex 064, then run the independent physical
checker and CPU/no-render replay.

## Tests

```powershell
python -m unittest discover `
  -s experiments/shared/codex-073-rua-roborsibench-aspire-cli-adapter `
  -p "test_*.py" -v
```
