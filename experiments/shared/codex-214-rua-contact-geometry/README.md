# Distinguish a push from a two-finger enclosure

[Study registration](../2026-12-28-codex-214-rua-contact-geometry.md) · [Reusable reader](../../../scripts/vla_diag_contact_geometry.py) · [Read-only panel](plan.json) · [Original failed gate](../codex-213-atlas-slide-handoff/README.md)

A binary contact mask answers **which fingers touched**. It does not say where they touched, whether the contact normals were opposite, or whether the object moved with the hand. Keep the mask. Record contact geometry and vertical travel next to it. Do not use these private channels as model input or as an automatic replacement for the task judge.

## Inspect your own hand-back

Python 3.10+, standard library. Start with a six-tick **synthetic** example or score your own evaluator packet:

```sh
V=scripts/vla_diag_contact_geometry.py
python -I -S "$V" --example > example.json
python -I -S "$V" --score example.json
```

From the trusted simulation loop, freeze the monitored body, all its collision geom IDs, both finger sets, reference height, axis, sampling schedule, total length and physical hand-back tick before scoring. Do not filter unsuccessful episodes. For example:

```python
from scripts.vla_diag_contact_geometry import VERSION, from_mujoco, event_card

# Evaluator side only. Obtain these IDs once from the compiled model.
packet = dict(schema=VERSION, horizon=280, handover=150, direction=1, samples=[])
z0 = float(data.xpos[target_body, 2])
for tick in range(1, packet['horizon'] + 1):
    step_once()  # exactly one physical control tick, no extra physics for observation
    row = from_mujoco(data, target_geoms=target_ids, left_geoms=left_ids,
                      right_geoms=right_ids, centre=data.xipos[target_body].tolist(),
                      dz=float(data.xpos[target_body, 2]) - z0, direction=packet['direction'])
    packet['samples'].append([tick, row])
card = event_card(packet)
```

Use `direction=1` for positive world X, `-1` for negative X, `None` for no predeclared push direction. For an external engine use `sample` with `(finger, world_position, normal)` **for every contact**; `finger` is 1 or 2 and the normal points from the finger toward the target. Positions are in metres. Preserve empty frames. If contact data, body mapping or a tick is missing, withhold the measurement. The reader cannot detect an omitted geom or a false timestamp supplied by a host. Retain controller and physical receipts independently.

The input row is `[height_um, left_count, right_count, min_dot, max_dot, closest_um, min_inward, min_behind_um, min_forward]`. Missing geometry is `null`, not zero. Angles are represented by dot products rounded to parts per million. Distances use micrometres. At each sample, cross **every** left contact point with **every** right one:

- `aligned`: all normal dot products ≥ 0.5. `same_side` additionally requires every point at least 1 mm behind the inertial centre along the requested axis and every normal projecting ≥ 0.5 along it. This describes geometry, not measured force or displacement.
- `opposed`: all normal dot products ≤ −0.5. `facing` also requires every pair at least 1 mm apart, with both normals projecting ≥ 0.5 toward the other point. `facing_lift` requires this and a body-origin rise of at least 30 mm on the **same** tick. It is not proof of force closure or of a completed transfer.
- `mixed`, `none`, `left`, `right`: do not resolve these by majority vote. `first3` is the last tick of the first three consecutive matches, not three arbitrary hits. `boundary` shows the return tick and the next tick. A hand-back does not imply success.

The CLI is an event recount, not a raw simulator audit. No policy call, privileged sensor or geometry data is needed at scoring time beyond the trusted reduced packet. A protocol that samples once per control tick cannot exclude unobserved substep events.

## Recount the archived controls

```sh
D=experiments/shared/codex-214-rua-contact-geometry
python "$D/card214.py"
python -m unittest discover -s "$D"  # also exercises the NumPy-based simulation adapter
python scripts/vla_diag_rua_audit.py --fairness
```

The public recount pins the [three initial observations](pilot.json.gz), [42 subsequent observations](rest.json.gz) and both earlier studies. It checks the published extrema and episode identities, not private raw contact points. In a separate local audit we recomputed all 12,600 monitored samples from 53,198 contact points and 124,010 cross-finger pairs. Only the first 280 ticks per tape were scored. The full state digest, including the second 280 ticks of the carry controls, matched in every replay.

| Source | Tapes | Bilateral ticks | Same-side push ticks | Inward-facing ticks | Inward-facing and raised ≥30 mm |
|---|---:|---:|---:|---:|---:|
| Stationary hand | 1 | 0 | N/A | 0 | 0 |
| Slide butter | 2 | 176 | 176 | 0 | 0 |
| Slide pudding | 2 | 174 | 174 | 0 | 0 |
| Carry butter | 20 | 2,760 | N/A | 2,760 | 2,420 |
| Carry pudding | 20 | 2,800 | N/A | 2,800 | 2,440 |

All four pushes and all 40 carry controls triggered three consecutive bilateral ticks. At **both** ticks 150 and 151 all four pushes were same-side, while the carry controls had opposing contact. The latter ticks are a time reference, not a new grant. The stationary control never touched the monitored target. No push axis was assigned to carry or stationary recordings.

These are **post hoc, privileged controls** on two object classes. The four pushes share one start; the [40 carry recordings](../codex-189-atlas-low-robot-witness/README.md) cover 20 starts with two destination assignments each. Contact samples are correlated, not 5,910 independent tests. These tasks used different workspaces and controllers. Do not infer a classifier accuracy, a policy score or a universal threshold. The original slide result remains 0/4 under its frozen rule; a separate support gap on one tape also remains unresolved. Prospective use should test new shapes, situations and policies, and record displacement, support and retreat independently.
