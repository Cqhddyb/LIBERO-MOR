# Codex 053 · RoboRSIBench ASPIRE run-bundle audit

This experiment is the artifact-side bridge between the documented
[RoboRSIBench ASPIRE policy flow](https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/policy-library/aspire/)
and our RUA pilot.  It consumes the outputs that the official run produces:

- `plan.json` (scene/target/protocol and dependency provenance);
- `model-usage.json` (gateway/policy usage ledger);
- `frozen-manifest.sha256` (the skill version used by Exam);
- optionally, the VLA-Diag command plan used to launch the run.

The audit is deliberately **not** the RoboRSIBench evaluator.  It does not
import an official success flag, start SAM3 or Contact-GraspNet, launch a
simulator, execute generated code, or modify the native VLA denominator.  A
passing receipt only says that the external run bundle is auditable and can be
attached to the separate host/worker and independent-check gates.

## Usage after a real ASPIRE run

```powershell
python experiments/shared/codex-053-rua-aspire-run-bundle-audit/aspire_run_bundle.py `
  --audit C:\runs\aspire-a1\direct\supermarket `
  --policy C:\policy\aspire `
  --plan plan.json `
  --usage model-usage.json `
  --frozen-manifest C:\policy\aspire\behavior\frozen-manifest.sha256 `
  --run-plan experiments/shared/codex-036-rua-aspire-interop/run_plan.json `
  --out experiments/shared/codex-053-rua-aspire-run-bundle-audit/receipts/a1.json

python experiments/shared/codex-053-rua-aspire-run-bundle-audit/aspire_run_bundle.py `
  --verify experiments/shared/codex-053-rua-aspire-run-bundle-audit/receipts/a1.json `
  --root C:\runs\aspire-a1\direct\supermarket
```

The optional admission fragment is a hash-only reference that can be embedded
in a future `codex-036` pilot receipt:

```powershell
python experiments/shared/codex-053-rua-aspire-run-bundle-audit/aspire_run_bundle.py `
  --fragment receipts/a1.json `
  --out receipts/a1.fragment.json
```

## Boundary

The eventual RUA score still requires all of the following, in separate
artifacts:

1. the package and run-bundle receipts here;
2. the isolated real Worker through the `codex-051` host adapter;
3. manual health evidence for SAM3 and Contact-GraspNet;
4. an Exam trace with an agent declaration;
5. VLA-Diag independent Check, strict/strict20/relaxed/weak and terminal hold;
6. CPU/no-render replay with matching action and initial-state digests.

`api.done()` remains a declaration rather than a score.  Official ASPIRE or
RoboRSIBench success numbers are not imported into the VLA-Diag RUA card.
The permanently sealed `libero_object` tasks 7--9 are rejected recursively if
they appear in the audited plan.

## Tests

```powershell
python -m unittest discover `
  -s experiments/shared/codex-053-rua-aspire-run-bundle-audit `
  -p "test_*.py" -v
```

Tests use a synthetic run bundle only; they add zero physical trials.
