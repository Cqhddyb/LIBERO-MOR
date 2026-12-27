# Codex 093 · Pi0.5 independent physical checker

> **Correction (Codex 095):** the archived 063/068 rollouts stopped at
> first goal. Their fixed-horizon outcomes are **unobserved**, not failures
> or weak successes. The historical commands below do not produce admissible
> fixed-horizon scores. See [the paired audit](../codex-095-pi05-language-independent-checker/README.md).


This experiment upgrades the Codex-063 Pi0.5 full-process extension from
`execution + exact replay admitted` to an independent physical diagnostic
checker candidate. It replays every recorded action on headless LIBERO physics,
parses the task's formal BDDL goal predicates, monitors finger contacts, and
computes strict, strict20, relaxed, and weak-compatible event fields without
calling `env.check_success()` as a score owner.

The checker is independent of the original evaluator's success label. The
recorded terminal digest is used only for replay parity; `official_success` is
not imported into any diagnostic score.

## Run on the original allowed host

```bash
python experiments/shared/codex-093-pi05-independent-physical-checker/pi05_independent_checker.py \
  --results experiments/shared/codex-063-v2-pi05-multisuite-full-process/evidence/2026-12-26-5090-15-retry1/results.jsonl \
  --source-manifest experiments/shared/vla-diag-v2-robustness/manifest_v2_core.json \
  --trace-root /data/chenqihang/vla-diag-work/traces/codex063_pi05_multisuite_full_process_retry1 \
  --libero-root /data/chenqihang/vla-diag-work/LIBERO-MOR/libero/libero \
  --out artifacts/rua/codex-093/pi05-independent-checker.json
```

Use `--limit 1` first for a smoke run. The run must be executed with
`CUDA_VISIBLE_DEVICES=""` and no renderer. It is expected to be slower than a
metadata-only replay because it evaluates goal predicates and contact masks at
every frame.

## Boundaries

- `libero_object` tasks 7--9 are rejected before replay;
- `env.check_success()` is not called by the checker;
- strict/strict20/relaxed/weak are owned by the BDDL + contact checker;
- official success, report files and the old CPU replay are parity evidence;
- `physical_trials=0` and `model_scores=0` remain unchanged until admission.
