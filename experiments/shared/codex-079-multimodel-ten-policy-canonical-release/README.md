# Codex 079 · canonical ten-policy VLA release

The repository already contains a separately audited Codex 024-B3 expansion of
the eight-policy cohort with **TBD-VLA** and **MolmoAct2-LIBERO**.  This
experiment promotes that verified output to one self-contained ten-policy
release pointer instead of leaving the main benchmark discovery split between
two directories.

## Evidence boundary

This is a release/provenance operation, not a GPU rerun.  The source audit must
verify:

- 5,255 applicable Core outcomes;
- 1,560 paired Pace outcomes;
- 10 ranked models;
- exact CPU replay coverage for every evaluated episode;
- Gate 0.3 and the frozen Core manifest hash for every card.

No RUA score is claimed, no official score is imported, and the frozen LIBERO
object tasks 7--9 remain untouched.

## Generate and verify

```powershell
python experiments/shared/codex-024-b3/audit_expansion.py `
  --verify experiments/shared/codex-024-b3/ten_policy

python experiments/shared/codex-079-multimodel-ten-policy-canonical-release/promote_ten_policy.py `
  --out artifacts/benchmark/multimodel_ten_policy_release_v1.json

python -m unittest discover `
  -s experiments/shared/codex-079-multimodel-ten-policy-canonical-release `
  -p "test_*.py" -v
```

The self-contained release files are under `release/` and include ten cards,
the ten-policy tables, the Pace figure, the paired audit and the source ledger.
