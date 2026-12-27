# Codex 069 · Pi0.5 language Diagnostic Card

> **Correction (Codex 095):** the archived 063/068 rollouts stopped at
> first goal. Their fixed-horizon outcomes are **unobserved**, not failures
> or weak successes. The historical commands below do not produce admissible
> fixed-horizon scores. See [the paired audit](../codex-095-pi05-language-independent-checker/README.md).


## Purpose

Codex 068 produced 24 admitted real-weight traces (12 clean and 12
`paraphrase/easy`) with exact CPU/no-render terminal replay, but intentionally
left strict/strict20/relaxed/weak outcomes unrecorded. Codex 069 attaches an
independent physical checker and emits a formal full-process Diagnostic Card.

The checker replays the recorded 7-D actions on headless LIBERO, parses the
frozen BDDL goal predicates, and uses the existing VLA-Diag contact-hygiene
verifier. It does **not** call `env.check_success()` to compute any outcome.
The prior CPU replay receipt is used as a provenance gate, while the checker
reruns the trajectory and independently derives the score.

This is an extension track. It does not modify the frozen v2 manifest, the P0
model table, or the sealed `libero_object` tasks 7--9.

## Run

```powershell
python experiments/shared/codex-069-v2-pi05-language-diagnostic-card/language_checker.py `
  --results experiments/shared/codex-068-v2-pi05-language-paraphrase/evidence/2026-12-26-H20-96-3-retry5/results.jsonl `
  --replay experiments/shared/codex-068-v2-pi05-language-paraphrase/evidence/2026-12-26-H20-96-3-retry5/cpu_replay.json `
  --manifest experiments/shared/vla-diag-v2-robustness/manifest_v2_core.json `
  --trace-root .cache/codex068_pi05_language_paraphrase_retry5_traces `
  --repo-root . `
  --out-dir artifacts/rua/codex-069-pi05-language-card
```

On a remote checkout, run with `CUDA_VISIBLE_DEVICES=""` and the checkout's
LIBERO/simulator `PYTHONPATH`. The output contains:

- `checker_receipts.jsonl` — independent per-episode physical receipts;
- `episodes.jsonl` — canonical full-process card rows;
- `diagnostic_card.json` — backend-neutral Diagnostic Card;
- `checker_run.json` — signed aggregate receipt.

A strict result is based on the final 10-step goal hold with no monitored finger
contact. `strict20` keeps its explicit follow-up denominator. `relaxed` allows
terminal contact only on the parsed receiver bodies. `weak_success` is true for
strict or relaxed completion; a relaxed-only row is labelled
`benign_collateral` rather than silently promoted to strict.

Timing remains unavailable for this extension because Codex 068 did not record
simulator clock or policy-wait/latency quantiles. The checker keeps those fields
null instead of inferring them from wall runtime.
