# Codex 356 · 349C RUA execution gate

This is the missing **execution-ledger layer** between the registered Codex 352
pilot and any future physical run. It does not execute a trial. It makes the
following invariants machine-checkable:

- all 24 registered cells are present exactly once;
- a cell moves only `planned → reserved → running → terminal`;
- reservation carries a host id and a resource lease id;
- manifest preflight and score-free external IPC must pass before start;
- `unknown_execution` and `rejected` are terminal and never retryable;
- the gate never produces a physical score or opens the score denominator;
- a future physical executor must provide explicit user/Codex/Gemini approval.

## Verification

```powershell
python -m unittest discover -s experiments/shared/codex-356-rua-execution-gate -p "test_*.py" -v
python experiments/shared/codex-356-rua-execution-gate/execution_gate.py
```

This commit is still `physical_trials=0`, `simulation_issued=false`, and
`scores_eligible=false`. It is safe to run without a GPU.
