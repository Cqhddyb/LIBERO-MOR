# Codex 084 · OOD exposure provenance gate

The existing held-out OOD manifest is useful, but `held_out_ood: true` currently
means that the **operator** (for example compression or camera shake) is held
out. It does not prove that an object identity, task template or language pool
was unseen during a model's pretraining/finetuning.

This package makes that evidence boundary executable:

- a model exposure ledger must distinguish `seen`, `unseen` and `unknown`;
- every `seen`/`unseen` record needs an audited evidence URI and SHA-256;
- a matched pair must preserve task geometry, init seed and action budget;
- architecture-vs-exposure conclusions remain blocked until equal-budget repair
  outcomes exist.

## Audit the current OOD manifest

```powershell
python experiments/shared/codex-084-ood-exposure-provenance-gate/ood_exposure_provenance_gate.py `
  --manifest experiments/shared/vla-diag-v2-robustness/manifest_v2_ood_l3c.json `
  --out artifacts/benchmark/codex-084/ood_exposure_provenance_audit_v1.json
```

With an audited ledger and matched pairs:

```powershell
python experiments/shared/codex-084-ood-exposure-provenance-gate/ood_exposure_provenance_gate.py `
  --manifest path/to/manifest.json `
  --exposure-ledger path/to/exposure_ledger.json `
  --matched-pairs path/to/matched_pairs.json `
  --out artifacts/benchmark/codex-084/audit.json
```

The current repository does not yet contain verified model training/exposure
records, so the first command must report `blocked_missing_exposure_provenance`.
That is an intentional audit result, not a failed benchmark run.

## Test

```powershell
python -m unittest discover `
  -s experiments/shared/codex-084-ood-exposure-provenance-gate `
  -p "test_*.py" -v
```
