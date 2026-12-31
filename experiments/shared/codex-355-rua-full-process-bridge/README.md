# Codex 355 · RUA → canonical full-process Diagnostic Card bridge

This experiment closes a missing benchmark plumbing step: a RUA host receipt can
now be converted into the same backend-neutral episode row used by native VLA
and RoboTwin/WAM, **but only when an independent VLA-Diag checker supplies the
physical outcomes**.

## Contract

- Worker declarations (`done`, `give_up`, or official ASPIRE score) never fill
  strict/relaxed/weak outcomes.
- The independent checker owns all outcomes, process events, OOD labels and
  trajectory/checker evidence.
- `unknown_execution` is converted to `NC`, not to a failed zero, and is never
  retried by this bridge.
- The host receipt must remain at `physical_trials = 0`, `model_scores = 0`,
  `official_score_claimed = false`, and `native_vla_leaderboard = false`.
- Sealed `libero_object` tasks 7--9 are rejected before card conversion.
- The resulting row is validated by the existing Codex 041 full-process card
  contract; no new denominator is introduced here.

## Scope

Pure Python conversion and tests only. No model, simulator, GPU, external
service, policy checkpoint or physical trial is started.

## Verification

```powershell
python -m unittest discover -s experiments/shared/codex-355-rua-full-process-bridge -p "test_*.py" -v
```

The physical RUA execution remains a separate experiment. It must first pass
Codex 354 manifest preflight, Codex 351 subprocess IPC, service-health receipts,
independent physical check and CPU/no-render replay.
