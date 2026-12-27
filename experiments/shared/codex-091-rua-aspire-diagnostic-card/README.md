# Codex 091 · RoboRSIBench/ASPIRE Diagnostic Card

This experiment adds the standardized **RUA Diagnostic Card** layer after the
Codex-090 ASPIRE run-evidence normalizer.

It is intentionally score-free.  The card exposes process observations that are
useful for a benchmark—exposure level, tool/program/action/verification/recovery
activity, explicit failure-stage tags, skill reuse evidence and timing fields—
without treating ASPIRE's `done()`, `report.json`, or official score as a
VLA-Diag label.

```text
ASPIRE plan/run/inspect
  -> Codex-090 normalized receipt
  -> Codex-091 RUA Diagnostic Card (process observations only)
  -> independent physical checker + replay
  -> strict/strict20/relaxed/weak labels
```

## Exposure boundary

- `Playground` is exposure evidence and is never score eligible.
- `Exam` is the independent evaluation phase.
- `Transfer Exam` is represented as `transfer_exam` and is used for skill
  transfer/generalization analysis.
- A failure-stage tag is only reported when the upstream trace explicitly emits
  it. The card does not infer an architecture cause from a process event.

## Run

```powershell
python experiments/shared/codex-091-rua-aspire-diagnostic-card/aspire_diagnostic_card.py `
  --receipt artifacts/rua/codex-090/aspire-b1-seed0-normalized.json `
  --trace runs/aspire-b1-seed0/events.json `
  --out artifacts/rua/codex-091/aspire-b1-seed0-card.json
```

`--trace` is optional. Without it the card remains valid but marks process
metrics as unobserved and remains score-free. For the public ASPIRE/CaP artifact
tree, prefer `--run-root`: the adapter reads `run.json`, `outcome.json`,
`evaluation/protocol.json`, `trace/events.jsonl`, `trace/calls/`,
`trace/model/turns.jsonl` and `episode/steps.jsonl` without importing policy code.
The `outcome.json` success fields remain evidence-only; timing buckets are
reported as process observations.

## Verification

```powershell
python -m unittest discover `
  -s experiments/shared/codex-091-rua-aspire-diagnostic-card `
  -p "test_*.py" -v
```
