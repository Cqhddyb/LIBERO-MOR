# Codex 058 · ASPIRE → VLA-Diag full-process card bridge

This is the evaluator-side bridge for a real RoboRSIBench/ASPIRE RUA run.  It
converts an ASPIRE host receipt plus an **independent VLA-Diag checker receipt**
into the canonical `codex-041` full-process episode schema.

The bridge deliberately does not read an ASPIRE/RoboRSIBench success flag.  It
requires the checker to provide strict/strict20/relaxed/weak outcomes, event
stages, timing and hashes.  Without a replay digest, it emits an explicit
`not_run` episode rather than a score.  Thus an ASPIRE `done()` declaration or
an official run result cannot enter the native VLA denominator by accident.

## Inputs

- `host-receipt`: normalized ASPIRE host/Worker trace with `trace_sha256` and
  `manifest_sha256`;
- `checker-receipt`: independent checker output using the contract in
  `contract.json`;
- `identity`: split (`clean`, `id`, `ood`, or `robustness`), condition,
  task identity and OOD axes.

## Output

The output is one canonical full-process episode JSON object.  It can be fed
to `scripts/vla_diag_full_process_card.py --episodes` after it is combined
with other episodes.  `physical_trials`, official scores and native-VLA
leaderboard fields remain outside the card and are never imported.

## Verification

```powershell
python -m unittest discover `
  -s experiments/shared/codex-058-rua-aspire-diagnostic-card-bridge `
  -p "test_*.py" -v
```

This commit contains only synthetic contract tests and adds zero physical RUA
trials.
