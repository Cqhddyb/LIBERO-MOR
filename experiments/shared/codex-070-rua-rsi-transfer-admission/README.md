# Codex 070 · RUA RSI transfer admission and RoboDojo task inventory

## Why this experiment exists

The ASPIRE/RoboRSIBench interface gives VLA-Diag a useful RUA lifecycle, but the
public RoboRSIBench policy bundle is not currently available in our checkout.
The community EmbodiedEvo design provides a second, concrete reference for the
same scientific requirement: writable Playground, frozen Skills/Lessons, fresh
Test workspaces, and no cross-test learning.  This experiment turns that
requirement into a backend-neutral admission contract that can be used by an
ASPIRE worker, an EmbodiedEvo-style coding agent, or a future RUA implementation.

This is **not** a physical result and does not import RoboDojo, RoboRSIBench, or
any external success score into VLA-Diag.

## Deliverables

- `manifest_robodojo42_rsi_v1.json`: the 42 public RoboDojo recipe names from
the pinned EmbodiedEvo source export (`2d8d905935d76bd7290ae05321d61992df6d53ef`)
and its pinned recipe manifest (`52300752080325086095854e01977a8cf281b684`).
Every task remains `candidate / not_implemented / not_run`. The manifest also marks a
12-task first wave for future paired evaluation; its diagnostic axes and
conditions are planning metadata only, not measured coverage.
- `task_inventory.py`: provenance and score-boundary validator.
- `rsi_transfer_admission.py`: fail-closed Playground → Direct Exam → Transfer
Exam admission. It checks fresh workspaces, immutable frozen knowledge, source
snapshot hashes, read/write events, declarations, and the sealed LIBERO object
7–9 boundary.

## Protocol boundary

| Phase | Workspace | Knowledge | Score |
| --- | --- | --- | --- |
| Playground | writable, reset allowed | skills/lessons may be written | never eligible |
| Direct Exam | fresh, no reset | read-only frozen snapshot | candidate only after VLA-Diag checker |
| Transfer Exam | fresh and distinct from source exam | exact frozen snapshot, no writes | candidate only after replay |

The admission receipt never evaluates physics. It only emits
`ready_for_independent_checker`; strict/strict20/relaxed/weak outcomes remain
owned by VLA-Diag's physical checker and CPU/no-render replay.

## Example

```powershell
python -m unittest discover `
  -s experiments/shared/codex-070-rua-rsi-transfer-admission `
  -p "test_*.py" -v

python experiments/shared/codex-070-rua-rsi-transfer-admission/task_inventory.py `
  experiments/shared/codex-070-rua-rsi-transfer-admission/manifest_robodojo42_rsi_v1.json
```

The Python API is intentionally explicit:

```python
from rsi_transfer_admission import build_admission
receipt = build_admission(
    request=..., workspace=..., frozen_manifest=..., frozen_snapshot=...,
    events=..., declaration=..., score_eligible=True,
)
```

A runner must supply host-owned receipts; this package will not manufacture an
exam result from a file existing on disk.

## What remains to run

For a real RUA trial we still need an executable policy/worker and a task
backend.  Once the RoboRSIBench bundle or an EmbodiedEvo-compatible LIBERO
worker is available, the order is:

1. Playground smoke, with no score;
2. freeze and hash Skills/Lessons;
3. Direct Exam clean + paired perturbations;
4. Transfer Exam on fresh workspaces;
5. VLA-Diag independent checker and CPU/no-render replay;
6. Diagnostic Card, separate from the native VLA leaderboard.

The experiment does not modify `EXPERIMENT_PLAN.md`, frozen P0 denominators, or
sealed LIBERO object tasks 7–9.
