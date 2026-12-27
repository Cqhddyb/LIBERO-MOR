# Do the skills work before the planner picks one?

[Registration](../2026-12-28-codex-175-rua-tray-transfer.md) · [Admission](gate.json) · [Roster](plan.json) · [Development](dev_controls.json) · [Transfer](transfer_controls.json) · [Card](card.json)

Two workspaces, one pair of packages, two destinations (plate and wooden tray).
Layout 0 in each room was used for development. Layouts 1–4 in each were
reserved for transfer. These are **eight transfer starts on two graphs**, not
32 independent tasks. The change of workspace also changes geometry.
These are **forced routes**, not autonomous choices. There are no VLM calls.

| Split | Original routes executable | Original verified strict | Additional strict / executed | Combined strict | Returned / issued | Can still act |
|---|---:|---:|---:|---:|---:|---:|
| Development | 4/8 | 4/4 | 4/4 | 8/8 | 24/24 | 16 |
| Transfer | 16/32 | 16/16 | 16/16 | 32/32 | 96/96 | 64 |

The original detector abstained on cream cheese in both rooms. A distinct
[thin-package detector](../../../scripts/vla_diag_atlas_thin_tool.py) could
supply the missing blue package from the same two views. It cannot change the
original pudding, plate or tray coordinates. Neither detector sees task IDs,
simulator poses or labels. Both use calibrated RGB-D and wrist information.
The 16 original transfer motions are shared between variants, not rerun.
Calling this a 50-point change in conditional SR would be incorrect.

All 32 transfer motions met strict, tolerant, first-pass and 20-tick follow-up
criteria, with no endpoint losses. All 16 destination pairs had identical
140-tick pickup prefixes (commands **and** states), then achieved both requested
destinations in separate trials with direct support and the alternative false.
Control wall time summed to 55.751 s for 448 simulated seconds. This is a
lockstep CPU control path, not deployment speed. Initial detection ran once
per start per tool (1.272 s primary and 1.243 s additional, including child
processes). Capture, reset and independent replay are not in the control time.

## Recount without a GPU

From the repository root with Python 3.10+ and NumPy:

```sh
D=experiments/shared/codex-175-rua-tray-transfer
python "$D/card175.py"
python -m unittest discover -s "$D"
```

To score another *additive* tool extension, use the [coverage counter](../../../scripts/vla_diag_rua_skill_coverage.py)
after verifying the physical receipts. The stable IDs correspond to the same
requests in both variants. `None` on an available route means an unknown outcome,
not failure. Never pass a claimed success directly from an agent.

```python
from scripts.vla_diag_rua_skill_coverage import coverage
print(coverage(['one', 'two', 'three', 'four'], [
    ('one', 'primary', True), ('two', 'added', False),
    ('three', 'added', None), ('four', 'blocked', None),
]))
```

This example has three available routes, two verified, one verified success and
one unavailable. Strict among verified is 1/2, not 1/4. The counter is **not**
for two different controllers changing the already executable trajectories.

## Independent physical reproduction

Use the [software-rendered simulator prerequisites](../codex-130-rua-stereo-transfer/README.md),
including the registered assets, robot and pinned Python stack. All output
folders must be new. Recounting is the normal entry point. The commands below
are for a separately authorized replication, not resubmission of uncertain work.
The checked-in controls and subsequent optical receipts bind to the exact
original images and predictions; changed inputs stop rather than being fitted.

```sh
python "$D/gate175.py" --run sensors
python "$D/skill175.py" --source sensors --dev initial
python "$D/routes175.py" --source sensors --base initial --dev thin
python "$D/motion175.py" --dev dev_run --primary initial --aux thin
python "$D/transfer175.py" --source sensors --run transfer_views
python "$D/motion175.py" --transfer transfer_run --primary transfer_views/primary --aux transfer_views/extra
```

Compare stable fields and replay commitments, not wall-clock equality. The
[raw-to-host gate](gate175.py) performs two actual reads per camera under each
of two reset goals. Its software renderer and the paired sensor evidence are
not interchangeable with a native VLA's RGB renderer.
