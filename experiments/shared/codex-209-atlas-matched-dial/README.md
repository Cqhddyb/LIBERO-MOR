# Horizontal alignment is not clearance to score a new workspace

[Registration](../2026-12-28-codex-209-atlas-matched-dial.md) · [Roster](plan.json) · [Stop record](stopped.json) · [Judge](../../../scripts/vla_diag_atlas_cycle.py)

**Stopped; no full pilot or panel score.** Independent from the [earlier round trip](../codex-208-atlas-stove-roundtrip/README.md): new objects, placements and seeds. This time the stove started on. The expected sequence was off, then on. The study fixture region was translated by 110 mm along X at scene generation, based on [earlier robot-relative measurements](../codex-159-atlas-workspace-geometry/README.md). No resets or body edits occurred at hand-back.

All three handovers passed. The spans of the initial angles and of the two horizontal coordinates relative to the base and the end effector were below the registered tolerances. Relative Z was −7 mm on the main and kitchen tables and −40 mm on the study table. The study passive control was replayed. A DOF 3 acceleration warning during the first active arm closed the panel. Horizontal matching alone did **not** guarantee valid simulation. The height difference, controller, contacts and initial conditions are not isolated here. Do not infer why an earlier simulation failed.

## What the two complete starts can check

On the main and kitchen tables, the two active continuations shared the first 280 commands and states. The first stable off run ended at tick 194. For the reversing controller the first stable on run of the second half ended at local tick 150. The passive branch also ended on, despite never completing the first operation. The same observed trajectories can answer two different physical questions:

| Criterion | Passive | Switch, then hold | Switch, then reverse |
|---|---|---|---|
| Final on for the last ten ticks | yes | no | yes |
| Complete both operations and withdraw | no | no | yes |
| Complete the first operation and keep it continuously | no | yes | no |

The last row is a **counterfactual rejudgment**, not another instruction executed by a model. The two post-grant goals require different decisions. Using only the final native predicate would also credit the passive control for restoring the initial state. No planner or camera was involved. The geometry controller is privileged and is not available to policies. Do not combine counts from stopped studies or treat these examples as a new policy denominator.

Exactly 7/72 branches were independently replayed, of which six belong to complete triples. One additional ticket was interrupted and 64 were never issued. Three of 24 starts were screened. The runner remains closed. From the repository root, use Python 3.10+ with NumPy (no simulation, weights or GPU):

```sh
D=experiments/shared/codex-209-atlas-matched-dial
python "$D/card209.py" --export new-dial-controls
python -I -S scripts/vla_diag_atlas_cycle.py 1 new-dial-controls/0.json --controls
python -m unittest discover -s "$D"
```
