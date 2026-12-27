# Codex 093 · Result report

- remote host: `5090-15` (CPU/no-render, `CUDA_VISIBLE_DEVICES=""`)
- rows replayed: `24/24`
- terminal state exact: `24/24`
- independent score owner: BDDL formal goals + `FourSuiteFingerMonitor` + `score_episode_events`
- official `env.check_success()` was not called by the checker
- `physical_trials = 0`
- `model_scores = 0`
- `official_score_imported = false`
- `sealed_holdout_touched = false`

## Score fields

The checker defines `weak` as “the formal goal conjunction was reached at least
once”; `strict`, `strict20`, and `relaxed` retain the audited terminal/contact
semantics. `strict20 = null` means the first strict streak was not followed by
20 sufficient frames, not zero.

The full per-row receipts and parsed BDDL semantics are in
`artifacts/rua/codex-093/pi05-independent-checker.json`.

## Result (2026-12-27)

The 24-row run completed on `5090-15` in CPU/no-render mode. All rows matched
recorded terminal state digests. The independent checker returned:

```text
strict:   0 / 24
relaxed:  0 / 24
strict20: NC / 24
weak:    24 / 24
```

The original Codex-063 observed-success field was not imported. This result is
therefore evidence that the old `24/24` observed success does not imply strict
physical success; it remains score-free until the common admission/Card layer
accepts it.
