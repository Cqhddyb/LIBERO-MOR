# Do the same control commands still work after a physical disturbance?

[Registration](../2026-12-27-codex-103-atlas-tbd-actuation-world.md) | [Frozen requests](plan.json) | [Paired outcomes and cost](card.json)

TBD-VLA, one Atlas tabletop, four package/destination requests and five related
starts. Reuse [20 AT08s references](../codex-031-atlas/native_table.json) in both
comparisons. They are **not** 40 independent baselines. No trial is selected by
clean success. This exploratory panel does not change the benchmark core.

## What changed?

At tick 37 the model has already returned its next 12 commands. The host either
multiplies Panda joint 2's torque command by 0.8 *after* OSC for 150 simulator
substeps (six control ticks), or pushes the assigned package toward the Y
centreline for 25 substeps (one tick, force = mass times 18 m/s^2). No object
pose is edited. All 40 episodes matched the clean physical state for 36 ticks
and the **same policy commands for 48 ticks**. Each then diverged in commands at
tick 49, the first replan after onset. This need not indicate intentional repair.

In ticks 37-48, the peak paired J2 angle deviation under attenuation was
13.00-27.09 mrad (median 20.89), relative to the clean trajectory, **not** a
requested joint angle. Peak paired displacement of the package under a push
was 21.02-23.45 mm (median 21.03). Both modes cleared their respective delivery
thresholds (1 mrad or 10 mm) on 20/20 pairs. There were no exclusions.

## Read the events together

All entries count episodes, except where follow-up or reaching strict defines
an opportunity. Each column uses the same 20 start/goal cells.

| Observation | Clean (reused) | Joint 2 attenuation | Lateral push |
|---|---:|---:|---:|
| First stable target grasp | 10 | 10 | 10 |
| Median first grasp tick, if grasped | 69 | 69 | 89 |
| Extra close segment | 13 | 14 | 18 |
| Regrasp | 5 | 3 | 4 |
| Ever strict | 6 | 7 | 5 |
| Strict for 20 more ticks / followed | 6/6 | 6/7 | 5/5 |
| Lost at final window / ever strict | 3/6 | 2/7 | 1/5 |
| Terminal strict | 3 | 5 | 4 |
| Tolerant | 4 | 5 | 4 |
| First pass | 2 | 2 | 0 |
| Tolerant with extra close | 2 | 3 | 4 |
| Other-object finger contact run >=3 | 13 | 13 | 13 |

- **Equal totals, different outcomes.** Clean and pushed both have four tolerant
  successes. Three are shared; start 1 / `br` is lost and start 2 / `ap` is
  gained. All four pushed successes involved extra close commands, only one a
  confirmed regrasp. Repeated closure is not necessarily recovery.
- **Early stability is not terminal stability.** All six clean strict streaks
  lasted another 20 ticks but only three were still strict at the end. The
  strict increases after disturbance are small (two and one new successes, no
  lost strict successes). They do not establish a beneficial effect or general
  robustness. Start 2 / `ap` accounts for a gain in both interventions.
- `strict` requires the final ten goal ticks to be free of monitored finger
  contacts. `tolerant` requires maintained goal, release and minimal collateral
  effect (at most two contact ticks, <=10 mm travel from the start and <=10 deg
  tilt of each bystander). It is not defined as a superset of strict. See
  [event definitions](../../../scripts/vla_diag_atlas_metrics.py).

The 40 new 280-tick trials made 960 requests. The action loops took 437.241 s
wall, including 245.220 s blocked, for 560 s simulated. Inference pauses
simulation: these are **lockstep**, not continuously advancing Pace scores.

## Recount without hardware

From the repo root with Python 3.10+ and NumPy:

```sh
D=experiments/shared/codex-103-atlas-tbd-actuation-world
python "$D/audit.py" --dev
python "$D/audit.py"
python -m unittest discover -s "$D" -q
```

The verifier reads [controls](controls.json.gz), [development](development.json.gz)
and [other starts](other_starts.json.gz), verifies command and state digests,
recomputes physical differences, opportunity denominators, transitions and
clocks, and checks the committed card byte for byte. It does not infer or
simulate again. The run separately checked all 40 action streams with fresh
no-render CPU processes and tested both new zero-strength hooks on one start.
`closed_loop.py --replay` requires the pinned AT08s simulator and a fresh
private replay directory with the corresponding primary record. Do not restart
an existing trial or submit the same reference commands as new model samples.
