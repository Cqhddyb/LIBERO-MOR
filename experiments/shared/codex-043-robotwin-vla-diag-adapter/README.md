# Codex 043: RoboTwin 2.0 → VLA-Diag adapter contract

## Scope

Codex 042 froze a score-free 50-task inventory. This step turns the inventory
into an executable admission contract for the official RoboTwin/XPolicyLab
runner. The contract records the exact official launch shape (`task_name`,
`task_config`, policy server, seed and device), but deliberately does not run
SAPIEN or import RoboTwin's `eval_success` as a VLA-Diag score.

## Evidence boundary

For every admitted episode we will retain:

- the official episode trace and action contract;
- the official `eval_success` value as a separate diagnostic field;
- VLA-Diag's independent checker digest;
- no-render replay digest;
- a canonical full-process card episode.

The official result and the VLA-Diag result remain separate. A task can enter a
benchmark table only after all six gates in `REQUIRED_GATES` pass.

## Verification

```powershell
python -m unittest discover -s experiments/shared/codex-043-robotwin-vla-diag-adapter -p "test_*.py" -v
python experiments/shared/codex-043-robotwin-vla-diag-adapter/robotwin_adapter.py --contract
```
