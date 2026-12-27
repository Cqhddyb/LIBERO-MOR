# A matched process card across input, actuation and environment changes

[Registration](../2026-12-27-codex-109-atlas-matched-process-card.md) |
[Registered keys](plan.json) | [Flat events](rows.json) | [Full card](card.json)

## Check the measured example

From a source checkout with Python 3.10+ and NumPy:

```sh
python scripts/vla_diag_atlas_panel.py verify
```

The command checks each source ledger and reconstructs the published card.
It makes no policy calls and does not rerun the independent physics processes.
The 20 [TBD-VLA controls](../codex-031-atlas/native_table.json) are reused once
across [three missed updates](../codex-105-atlas-tbd-missed-observation/README.md),
[two corrections](../codex-108-atlas-tbd-language-choice/README.md) and
[two physical interventions](../codex-103-atlas-tbd-actuation-world/README.md).
These are four different requests at five related starts of one tabletop,
not 160 scenes. The 40 ambiguous requests are shown separately, never assigned
an arbitrary answer or added to strict SR. No RUA score enters this panel.

* `ever_strict` requires a ten-tick strict streak anywhere. `strict20_if_followed`
  is defined only if 20 more ticks can be checked. `strict` is the final
  ten-tick check. A followed streak can pass and then be lost.
* `tolerant` checks maintenance, release and minimal collateral effect. It need
  not contain all strict passes. An extra close command is not a confirmed
  regrasp. See [event definitions](../../../scripts/vla_diag_atlas_metrics.py).
* `task_ever_strict` counts goals with at least one **terminal** strict pass
  over measured starts, not within-episode retry ability. Inspect the per-goal
  counts alongside this statistic. An axis can have equal total SR but lose a
  previously solved case and gain another one.
* `loss_events` adds losses across axes. `distinct_losses` counts affected
  clean request keys once. `retained_all_given_clean` asks how many successful
  controls stay successful on every axis, on the complete-case intersection.
  The denominator may be very small. `other_starts` excludes development
  layout 1; it is a sensitivity check, not a new held-out benchmark.
* Waiting is included in control wall time. Wall minus simulated time is not
  inference time. The simulator pauses during inference (lockstep, not Pace).

## Score your own verified episodes

The [scorer](../../../scripts/vla_diag_atlas_panel.py) is independent of
TBD-VLA, the simulator and the particular set of conditions. Reuse its format,
not the example model ID. This command tests the interface on public data:

```sh
D=experiments/shared/codex-109-atlas-matched-process-card
python scripts/vla_diag_atlas_panel.py score --plan "$D/plan.json" \
    --pin 7eb411c107c417c2a4f3d7ba20b0affbd3f89d4e324d0da9623326f13dcb20cb \
    --rows "$D/rows.json"
```

1. Register `schema`, `identity`, `axes` and `starts` **before** collecting
   results. Bind model, adapter, scene, budget, seed and intervention version
   into distinct request keys. Each task/start has a `clean` key and exactly
   one key per declared axis. Pin `digest(plan)` independently of the results.
2. Collect public inputs and verify the actual perturbation, initial match,
   action trace, physics replay and terminal checks separately. Keep all
   controls even if they failed. Never use a task with multiple valid answers
   in this binary-outcome file. Do not give the model any scoring fields.
3. Emit one row per registered key. `reference` is the matching clean key,
   including for clean itself. `axis` must match the plan. For `eligible`,
   include all `EVENTS` fields. Only the two opportunity-dependent events may
   be null. For `NC`, `invalid` or `not_run`, use `events: null`, not a vector
   of failures. A missing row or duplicate is an error, not an exclusion.
4. Keep the returned `status` counts, matched denominators and common-start
   count. The `score` command checks alignment and semantic consistency, not
   the authenticity of user-supplied observations. The `verify` command
   additionally checks the measured example against its source receipts.

## What the common denominator changes

| Condition | Terminal strict | Tolerant | First pass | Distinct goals solved at least once |
|---|---:|---:|---:|---:|
| Clean | 3/20 | 4/20 | 2/20 | 3/4 |
| Missed external update | 3/20 | 6/20 | 1/20 | 2/4 |
| Missed wrist update | 5/20 | 6/20 | 1/20 | 3/4 |
| Missed end-effector Y | 2/20 | 4/20 | 1/20 | 2/4 |
| Correct package | 5/20 | 5/20 | 3/20 | 3/4 |
| Correct destination | 4/20 | 4/20 | 1/20 | 3/4 |
| Joint 2 attenuation | 5/20 | 5/20 | 2/20 | 4/4 |
| Object push | 4/20 | 4/20 | 0/20 | 3/4 |

**Same strict rate, different task coverage.** Clean and the missed external
update both pass 3/20. Clean solves `ap`, `ar`, `bp` once each. After one
missed update the three successes are `ap` twice and `bp` once. Task coverage
falls even though the aggregate is unchanged.

**Five losses affect only two clean cases.** The three missed-input variants
all lose start 0 / `ar` (still tolerant); the two explicit corrections both
lose start 3 / `bp` (also no longer tolerant). Only start 4 / `ap` stays
strict in all seven variants. This is 1/3 retained given clean, not 1/3 of
all 20 starts and goals. The same strict pattern holds without development
layout 1. Both physical interventions preserve all three clean strict cases,
but the push loses one tolerant case. These observations do not show that a
perturbation helps or identify an architectural cause.

Across the 160 determinate and 40 set-valued trials: 56,000 ticks and 4,800
model requests. Summed control times: 2,210.272 s wall, 2,800 s simulated,
1,236.757 s blocked. This join adds no trials or inference. All examples
are exploratory and outside the formal Core and Pace tables.
