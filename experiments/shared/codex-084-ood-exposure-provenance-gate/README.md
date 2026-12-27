# Codex 084 · OOD exposure provenance gate

The existing held-out OOD manifest is useful, but `held_out_ood: true` currently
means that the **operator** (for example compression or camera shake) is held
out. It does not prove that an object identity, task template or language pool
was unseen during a model's pretraining/finetuning.

**v1 is operator-only.** This format has no verifiable checkpoint–sampler–request
join. It cannot unlock an unseen-object claim, even if both ledgers are present.
Use the [stage-bound pair check](../../../scripts/vla_diag_target_pairs.py) for a
narrower supervised-target contrast. Neither tool establishes visual novelty.
The example files contain deliberate placeholders and are not valid evidence.

The legacy declaration checks are:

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

To check the syntax of additional declarations (still blocked):

```powershell
python experiments/shared/codex-084-ood-exposure-provenance-gate/ood_exposure_provenance_gate.py `
  --manifest path/to/manifest.json `
  --exposure-ledger path/to/exposure_ledger.json `
  --matched-pairs path/to/matched_pairs.json `
  --out artifacts/benchmark/codex-084/audit.json
```

Both commands report `blocked_missing_exposure_provenance` (exit 2) for valid
input. Malformed hashes or contradictory claims are rejected. v1 does not
read any URI or verify that its bytes exist. See the
[finite supervised sampling audit](../codex-146-supervision-exposure/README.md)
for evidence scoped to specific update runs.

## Test

```powershell
python -m unittest discover `
  -s experiments/shared/codex-084-ood-exposure-provenance-gate `
  -p "test_*.py" -v
```
