# Same goal, different workspace: a native policy measurement

```sh
python experiments/shared/codex-110-atlas-four-workspaces/card110.py
```

This offline check needs Python 3.10+ and NumPy. It validates the selected
starts, asset manifest pin, published paired reset and camera evidence, inherited
keys and hardware-specific responses. It reconstructs [the card](card.json)
from receipts rather than re-running the policy or replaying private trajectories.
A missing stratum cannot produce an overall score.

## Denominators

[Plan](plan.json) · [20 scene handovers](admission.json) · [Registration](../2026-12-27-codex-110-atlas-four-workspaces.md)

- Four workspaces × five object pairs × four instructions. Take the first
  admitted layout per object pair and workspace, not the best policy result.
  These are **20 scene graphs and 80 scene-specific requests**, not 80 novel
  tasks or independent scenes. Four clean cells were already measured on the
  same starting state. They are verified and reused, never dispatched again.
- Collapse by target and *actual* destination: 10 plate instructions each
  repeated across four workspaces, 10 basket instructions repeated twice and
  10 wooden-tray instructions repeated twice. Basket and tray are different
  goals. `any_room` asks whether the semantic task ever succeeded, `every_room`
  whether it succeeded in every tested workspace. The different replication
  counts matter. Read each destination separately as well as the 30-task total.
- Native TBD-VLA, 280 control steps at 20 Hz, policy queries every 12 ticks,
  24 calls per request. One independent no-render CPU replay per new trajectory.
  Strict and tolerant success use different contact criteria. First-pass success,
  ever reaching the strict window and losing it before the endpoint are separate.
  No follow-up opportunity means undefined. Action wall time includes blocking
  inference; this is simulation lockstep, not deployment Pace.

## Hardware is not an invisible nuisance variable

The [first new episode](first.json) had concurrent load. Its physics passed;
its clock is marked separately. The [55-episode stratum](alternate.json.gz)
reproduced all required physical and visual starts for its admitted cells.
Matching CPU numerical settings was necessary in our checks. The living-room
external cameras still differed on that platform, so the remaining 20 keys
ran on a [separate verified renderer](living_equivalence.json) with the original
[synthetic policy responses](reference.json.gz). The 55-episode platform did
not match the original action block hashes on the six synthetic inputs. We
therefore report layers separately. The differences between workspaces cannot
be assigned solely to scene, model architecture or training exposure. These
are not audited unseen objects or an expansion of the main frozen denominator.

## Measured outcomes

| Workspace | Grasp | Ever strict | Terminal strict | Tolerant | First pass | Lost after reaching |
|---|---:|---:|---:|---:|---:|---:|
| Main | 8/20 | 5/20 | 4/20 | 3/20 | 2/20 | 1/5 |
| Kitchen | 6/20 | 4/20 | 2/20 | 2/20 | 1/20 | 2/4 |
| Living | 2/20 | 1/20 | 1/20 | 1/20 | 1/20 | 0/1 |
| Study | 5/20 | 2/20 | 1/20 | 1/20 | 1/20 | 1/2 |
| All | 21/80 | 12/80 | 8/80 | 7/80 | 5/80 | 4/12 |

Seven of 30 repeated goals succeeded somewhere, but only one succeeded in
every applicable workspace: the red coffee mug into the basket (main and
living). Plate goals: 1/10 somewhere and 0/10 everywhere across four rooms.
Basket: 4/10 and 1/10 across two rooms. Tray: 2/10 and 0/10 across two rooms.
A single start per graph does not estimate repeatability within that graph.

Of 12 episodes ever reaching strict, 11 had a full subsequent 20-tick window;
9 of those 11 passed it. A follow-up is not an endpoint guarantee. The 76 new
trajectories used 1,824 requests and 21,280 ticks. Summing episode clocks
across devices gives 1,064.00 simulated seconds, 663.10 action-loop wall
seconds and 299.08 blocked seconds. This is neither elapsed batch time nor
an estimate under a continuously running physical clock.
