# Does the skill that worked for this name still work at another table?

[Registration](../2026-12-29-codex-250-rua-target-transfer.md) · [Original matched sessions](../codex-182-atlas-molmo-workspaces/README.md) · [Input-only roster](plan.json) · [Transfer evaluator](../../../scripts/vla_diag_rua_transfer.py)

This is a **one-delegation, offline control**. Think of a dispatcher with two skills and a notebook of previous outcomes. For a test instruction it can choose one whole measured execution. It cannot combine their actions, observe how a run starts, change its mind or see a test result. This tests what target-specific feedback buys a simple dispatcher, not an online agent or a third VLA.

## Two views of the same decision

Each start supplies four instructions: the first object to the plate or the second receiver, then the second object to each. We require both 280-tick lockstep executions per instruction, with the same start and both initial camera commitments. Left is TBD-VLA; right is MolmoAct2. Within a transfer pair the physical workspace changes but the layout number, names, bystander and four instructions match. Geometry and images need not remain identical **between** workspaces.

1. Train on `main` and test on `living` (30 groups), separately train on `kitchen` and test on `study` (32 groups). These provide 248 primary decisions across 62 starts. Reverse both arrows as a sensitivity check. Each request now supplies a source example for the other direction: **do not pool directions**.
2. For each object pair, remove both full target names from all source requests. Use only the remaining eight names on that route. For each destination count strict wins, choosing the left skill on equal totals. No model sees a slot number, physical key, image, pose, reference answer or test history. A held-out name can share words with other names.
3. Add two source instructions, one per destination, with both skills' strict bits. If exactly one skill passed for this sentence, prefer it next time this exact sentence occurs. Otherwise keep the destination default. The evaluator supplies these examples in three ways: the **partner's** two examples (requested name withheld), the **requested** name's examples (matched), or the partner's feedback incorrectly attached to the requested name (misbound). Each arm gets the same amount of supervision. Roles rotate by test question; this is not one deployed model. In particular the withheld arm uses the destination default by construction.
4. The exam supplies the prompt alone. The evaluator joins the chosen index to an outcome **after** routing. Only one policy passing is an opportunity for meaningful selection. If both fail, this pair of recorded trajectories offers no successful choice; the task is not necessarily impossible. If both pass, selection cannot increase strict SR but can still change time or contact quality.

## Recreate the roster

```sh
D=experiments/shared/codex-250-rua-target-transfer
P=7ffe8f43d116769fa320e70808da8740a6caa631ac6d5400e048607192b5891f
python -B -I -S scripts/vla_diag_rua_transfer.py "$D/plan.json" --pin "$P"
python -B -I -S "$D/test_transfer250.py"
# Full source verification: Python 3.10+, NumPy, Pillow, new local output directory.
python -B experiments/shared/codex-182-atlas-molmo-workspaces/card182.py --export fresh-182
python -B "$D/plan250.py" fresh-182
```

The small check validates the roster against the registration, **not** the original physical execution. [The parent reader](plan250.py) rechecks four full bundles before joining the original profile and same-layout gates. In the plate/basket route, 20 missing-room, 28 changed-layout and 12 off-profile or unknown-profile slots were excluded in that order. In the plate/tray route these counts were 40, 4 and 8. There were no partial matched quartets. Background sizes range from 88 to 100 and 100 to 110 source instructions respectively, before the two examples. These folds overlap. The evidence describes what the **dispatcher** was told about targets, not pretraining, visual novelty or whether a low-level skill had previously manipulated them.
