# Codex 047 · ASPIRE admission contract

This package records the exact boundary accepted from the RoboRSIBench ASPIRE documentation. It is a static contract gate, not a physical run.

```powershell
python -m unittest discover -s experiments/shared/codex-047-rua-aspire-admission -p "test_*.py" -v
```

The official `Policy(BasePolicy)` worker remains the RUA front end. VLA-Diag owns the task environment, observation permissions, action admission, independent Check, strict/strict20/relaxed/weak scoring, replay, and final denominator. ASPIRE declarations and official scores are never imported as VLA-Diag scores.
