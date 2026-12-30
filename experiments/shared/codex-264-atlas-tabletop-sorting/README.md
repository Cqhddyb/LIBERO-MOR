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

## Paired camera qualification

**175/175 physically admitted starts passed the two-view gate.** [First pair](egl_pilot.json) · [Complete camera receipts including that pair once](egl.json.gz) · [Independent reader](check_views264.py). Each of the two instructions per start ran a separate 30-tick reset. All 350 traces and endpoints matched the CPU reference. Both views and segmentation counts were identical across assignments and the front/wrist views differed within each assignment. The smallest of the four required front-view object areas across admitted starts was 166 pixels at 256² (threshold 86). These are 700 recorded RGB hashes, not 700 distinct scenes. The five physics exclusions were not submitted for rendering.

Require **both** [movement witnesses](../codex-267-atlas-tabletop-witness/README.md) as a separate condition before any policy trial. Do not add successes from single directions or infer model coverage from visibility. No camera images are distributed.

## Independent checks

From the repository root with Python 3.10+, no GPU or network. The first two commands need only the standard library; the tests also use NumPy and Pillow. The optional native parser check requires BDDL 1.0.1.

```sh
D=experiments/shared/codex-264-atlas-tabletop-sorting
python -B -I -S "$D/plan264.py"
python -B -I -S "$D/independent264.py" 101c0ab00208ca424c3028fe64d3ee13fac18f642d91b94e1f52d852fae86103
python -B -I -m unittest discover -s "$D"
python -B -I "$D/plan264.py" --native
python -B -I -S -c "import sys, runpy; sys.path.insert(0, sys.argv.pop(1)); runpy.run_module('check_views264',run_name='__main__')" "$D" \
  885943d185078f5916ea4322d6f18478907df69ca0d35eca2f29e5a6d5a72dba \
  984fd73b8378a206f2e1eeda96e94a15ac93c1f6cb39af9810d874416d600756
```

The independent counter does not use the simulator or the decision code. It checks the recorded evidence, not the private state trajectory. Arrays in `by_previous_surfaces` count distinct meanings with 0, 1, 2, 3 or 4 new qualified tables, not new actions. Never pass the plan, reset receipts or privileged state to an agent.

For a separately registered reproduction use the [187 assets](../codex-187-atlas-low-workspaces/README.md) and [pinned software](../codex-031-atlas/reset.json). With CUDA hidden, use `gate264.py --root NEW --workers 4`, verify the four pilot pairs, then add `--pilot-pin DIGEST` for the remaining 176 in the same root. The digest is SHA-256 over canonical JSON without a trailing newline. A failed or uncertain execution is not permission to retry.
