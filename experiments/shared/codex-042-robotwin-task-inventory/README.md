# Codex 042: RoboTwin 2.0 task-extension inventory

## Decision

The benchmark needs a task bank beyond LIBERO/LIBERO-Plus. This experiment
records the official RoboTwin 2.0 task catalog as a **score-free extension
candidate**, not as a completed adapter or a result table.

The manifest contains the 50 tasks listed by the official RoboTwin task page.
Twelve are marked as a balanced first-wave candidate set covering ranking,
pick/place, handover, open/close, tool use, dynamic motion and stacking. The
labels are planning metadata; they are not claims about the task's learned
semantics.

## Admission rule

Every task remains `adapter_status=not_implemented` and `score_status=not_run`
until all gates are independently satisfied:

1. source revision or page digest;
2. observation/action contract;
3. independent task checker;
4. strict/relaxed/weak-success definitions;
5. perturbation and action replay;
6. CPU/no-render replay.

This manifest does not change the frozen `EXPERIMENT_PLAN.md`, does not import
external benchmark scores, and does not read or alter sealed LIBERO object tasks
7--9.

## Verification

```powershell
python -m unittest discover -s experiments/shared/codex-042-robotwin-task-inventory -p "test_*.py" -v
python experiments/shared/codex-042-robotwin-task-inventory/task_inventory.py experiments/shared/codex-042-robotwin-task-inventory/manifest_robotwin2_task_inventory_v1.json
```
