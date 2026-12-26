# Codex 072 · RUA first-wave IPC smoke

This is the first end-to-end integration gate for the new RUA path. It uses a
synthetic `Policy(BasePolicy)` only to prove transport and admission semantics:

```text
Codex 071 matrix row
  -> isolated Codex 060 Worker IPC
  -> Codex 070 Direct Exam admission
  -> Codex 070 Transfer Exam admission
```

It is deliberately **score-free**. No simulator, external model, physical
trajectory, official RoboRSIBench score or native VLA leaderboard row is
created. The real policy bundle must pass this same gate before a physical
trial is admitted.

## Verification

```powershell
python -m unittest discover `
  -s experiments/shared/codex-072-rua-rsi-firstwave-ipc-smoke `
  -p "test_*.py" -v

python experiments/shared/codex-072-rua-rsi-firstwave-ipc-smoke/rsi_ipc_smoke.py
```

The smoke proves process isolation, a child-worker declaration, Direct/Transfer
frozen-snapshot binding, fresh workspaces, and the zero-score boundary. It does
not prove physical task success.
