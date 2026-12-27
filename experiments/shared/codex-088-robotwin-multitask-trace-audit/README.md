# Codex 088 · RoboTwin multi-task trace audit

This experiment turns an existing held-out RoboTwin/LingBot-VLA run into a
self-contained **trace-only** evidence package for the broader benchmark. It
covers four procedural tasks and seeds 51--53, records execution timing, action
budget exhaustion, object-intent diagnostics and source hashes, but it does not
import RoboTwin's `success` flag as a VLA-Diag score.

The run is useful for the benchmark's multi-angle scope:

- task-level coverage beyond LIBERO/LIBERO-Plus;
- held-out-seed transfer evidence;
- real-clock / simulated-clock ratio and policy-latency summaries;
- failure-stage evidence (`budget_exhaustion` versus `ik_failure`);
- object-intent and instruction/task provenance.

It is deliberately **not score-eligible yet**. The copied reports contain an
official runner trace and timing, but no independent physical checker,
perturbation replay or CPU/no-render replay. There is also no audited exposure
ledger, so this experiment does not claim unseen-object OOD or an architecture
barrier.

## Verify

```powershell
python experiments/shared/codex-088-robotwin-multitask-trace-audit/audit_robotwin_trace.py `
  --evidence-dir experiments/shared/codex-088-robotwin-multitask-trace-audit/evidence `
  --out artifacts/benchmark/codex-088/robotwin_multitask_trace_audit_v1.json
python -m unittest discover `
  -s experiments/shared/codex-088-robotwin-multitask-trace-audit -p "test_*.py" -v
```

The official success field remains under `official_evidence` and is never
used to populate `model_scores`, `physical_trials`, strict/strict20, relaxed or
weak success.

