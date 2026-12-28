# Signed tabletop slide: transport is not task completion

[Registration and decision](../2026-12-28-codex-213-atlas-slide-handoff.md) · [Generator and task judge](../../../scripts/vla_diag_atlas_slide.py) · [Pilot signals](pilot.json.gz)

**Stopped at the first of 24 starts.** No model was queried. This is a controller and measurement check, not a policy score. Do not put the remaining 92 requests or 23 idle controls into any evaluated denominator.

```sh
D=experiments/shared/codex-213-atlas-slide-handoff
python "$D/card213.py" --pilot
python -m unittest discover -s "$D"
```

The recount needs Python 3.10+ only. It reads signed displacements and contact masks, not a success field. It cannot verify raw simulator states without the private recordings. To inspect a generated task separately:

```python
from scripts.vla_diag_atlas_slide import generate, score
meta, bddl = generate(0, 1)  # butter toward the robot
# Export only meta['instruction'] and the allowed sensor profile to a worker.
# After 280 physical steps: score(evaluator_signals, meta['goal'])
```

The BDDL `On` goal uses the nominal zone. The evaluator measures actual displacement from the settled start. One start has two objects × two directions, plus **one** stationary control. The whole action tape goes through a separate process with a skill grant at ticks 131–150. On return the old ticket must not move the robot or consume the new ticket. Compare exact commands, states, simulated time and all samples. The replay is not a new policy trial. The privileged reference controller and replay have different CPU workloads. Their wall times are budget checks, not policy latency.

| Main table, start 0 | Signed final travel, mm | Both fingers, ticks | 3 consecutive samples without original support | Nominal / released last 20 | Strict / tolerant |
|---|---:|---:|---|---|---|
| Butter away | 93.853 | 84 | yes | yes / yes | no / no |
| Butter toward | 93.276 | 92 | no | yes / yes | no / no |
| Pudding away | 94.389 | 82 | no | yes / yes | no / no |
| Pudding toward | 93.370 | 92 | no | yes / yes | no / no |

All five transport checks passed. All four active traces had finger contact on ticks 150 **and** 151. None had entered its goal zone at hand-back; first entry was at tick 172 in every case. Idle satisfied none of the four goals. The first 20-sample released windows ended on ticks 216/222/216/222.

The pilot required at least one object to pass strictly in both directions. Neither did. The same three-sample bilateral-contact veto fired on all four, even though the largest sampled vertical excursion was 0.155 mm. Bilateral contact is a measured event, **not proof of a grasp**. Likewise a contact gap is not a measured lift. Keep this result even if future geometry checks identify a better rule. No other start was authorized.
