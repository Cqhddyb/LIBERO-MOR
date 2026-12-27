# Codex 094 · Pi0.5 full-process Diagnostic Card

> **Correction (Codex 095):** the archived 063/068 rollouts stopped at
> first goal. Their fixed-horizon outcomes are **unobserved**, not failures
> or weak successes. The historical commands below do not produce admissible
> fixed-horizon scores. See [the paired audit](../codex-095-pi05-language-independent-checker/README.md).


This experiment converts the Codex-093 independent checker into the standard
four-field Diagnostic Card while keeping the result **pending common
admission**. It deliberately exposes the difference between the old observed
success field and independent physical labels.

```powershell
python experiments/shared/codex-094-pi05-full-process-diagnostic-card/pi05_diagnostic_card.py `
  --checker artifacts/rua/codex-093/pi05-independent-checker.json `
  --admission experiments/shared/codex-063-v2-pi05-multisuite-full-process/evidence/2026-12-26-5090-15-retry1/admission_receipt.json `
  --out artifacts/rua/codex-094/pi05-full-process-card.json
```

The official admission receipt is included only as `official_evidence`; it is
never used to calculate strict, strict20, relaxed, or weak.
