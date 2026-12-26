# Codex 060 · ASPIRE Worker IPC boundary

This experiment adds the first **actual process boundary** between a VLA-Diag
host and an external RoboRSIBench/ASPIRE-shaped `Policy(BasePolicy)` worker.
The host starts a loopback JSONL server and a child process; the child receives
only a narrow public API proxy.  The host keeps ownership of observations,
actions, timing, receipts, the independent checker boundary, and the
benchmark denominator.

## What this proves

- `policy.py` is imported only in the child process;
- the child can use `handshake()` and `interact()` through the documented API
  shape;
- `api.read()` and `api.action()` become host-owned events;
- unauthorized observation keys are rejected across the process boundary;
- the receipt records the isolated transport and hashes child stdout/stderr;
- the score boundary remains `physical_trials = 0`, `model_scores = 0`.

The test fixture is synthetic and is **not** a physical RUA score.  A real
admission still requires a trusted RoboRSIBench runtime/runner, manual
SAM3/Contact-GraspNet health receipts, an independent VLA-Diag Check, strict
and strict20 outcomes, and CPU/no-render replay.

## Run

```powershell
python -m unittest discover `
  -s experiments/shared/codex-060-rua-aspire-worker-ipc `
  -p "test_*.py" -v

python experiments/shared/codex-060-rua-aspire-worker-ipc/aspire_worker_ipc.py
```

## Integration boundary

Once the public RoboRSIBench runner is available, its worker connection can be
attached to the same host-owned dispatch layer.  We do not import an official
score or treat `done()`/`give_up()` as an independent physical result.
