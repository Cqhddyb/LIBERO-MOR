# Two-bin sorting on the four higher Atlas tables

[Protocol](../2026-12-29-codex-264-atlas-tabletop-sorting.md) · [Compiler](../../../scripts/vla_diag_atlas_table_sorting.py) · [Roster](plan.json) · [Pilot](cpu_pilot.json) · [CPU evidence](cpu.json.gz) · [Earlier two surfaces](../codex-224-atlas-two-bins/README.md)

**175 of 180 new object graphs passed paired physical reset.** This is not a policy score or a release of 350 runnable benchmark requests. Camera agreement, robot demonstrations and policy evaluation are separate stages. The four rooms already existed. The 90 meanings are reused: put A in the wooden tray and B in the basket, or exchange the destinations at exactly the same start. These `p` and `r` are both containment regions; there is no plate.

| Existing surface | New graphs | Both assignments reset cleanly | Candidate requests after physics |
|---|---:|---:|---:|
| Main | 45 | 45 | 90 |
| Kitchen | 45 | 45 | 90 |
| Living room | 45 | 40 | 80 |
| Study | 45 | 45 | 90 |

All 180 pairs matched each other at initialization, over 30 neutral steps and at handover. **Matching is not enough.** In the living room, all five graphs with the milk carton in the second target slot had robot contact with it before any policy could act. It drifted 113.2–132.3 mm. Both branches were excluded in each case, with no replacement. These events are not failures of the tested controller. Do not infer that milk is always infeasible or that contact alone caused the motion.

| Previously measured surfaces per meaning in [245](../codex-245-atlas-native-complement/README.md) | Meanings | Pass on three new tables | Pass on all four |
|---|---:|---:|---:|
| None | 8 | 8 | 0 |
| One | 58 | 2 | 56 |
| Two | 24 | 0 | 24 |

The original 58 single-surface meanings now have physical reset candidates on at least three additional tables. They remain single-surface in the [measured inventory](../codex-262-atlas-placement-inventory/README.md) until actual policy trials are available. For matched comparisons use the common eligible meanings, not unequal surface totals. No demonstration, learned prediction, agent call or model score is included here.

## Independent checks

From the repository root with Python 3.10+, no GPU or network. The first two commands need only the standard library; the tests also use NumPy and Pillow. The optional native parser check requires BDDL 1.0.1.

```sh
D=experiments/shared/codex-264-atlas-tabletop-sorting
python -B -I -S "$D/plan264.py"
python -B -I -S "$D/independent264.py" 101c0ab00208ca424c3028fe64d3ee13fac18f642d91b94e1f52d852fae86103
python -B -I -m unittest discover -s "$D"
python -B -I "$D/plan264.py" --native
```

The independent counter does not use the simulator or the decision code. It checks the recorded evidence, not the private state trajectory. Arrays in `by_previous_surfaces` count distinct meanings with 0, 1, 2, 3 or 4 new qualified tables, not new actions. Never pass the plan, reset receipts or privileged state to an agent.

For a separately registered reproduction use the [187 assets](../codex-187-atlas-low-workspaces/README.md) and [pinned software](../codex-031-atlas/reset.json). With CUDA hidden, use `gate264.py --root NEW --workers 4`, verify the four pilot pairs, then add `--pilot-pin DIGEST` for the remaining 176 in the same root. The digest is SHA-256 over canonical JSON without a trailing newline. A failed or uncertain execution is not permission to retry.
