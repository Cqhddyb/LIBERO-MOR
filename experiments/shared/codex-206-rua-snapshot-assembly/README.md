# Which observation may the supervisor see at hand-back?

[Registration](../2026-12-28-codex-206-rua-snapshot-assembly.md) · [Python helper](../../../scripts/vla_diag_rua_snapshot.py) · [Original sensor references](registration.json) · [Audit](card206.py) · [Counts](card.json)

Use **one fixed snapshot** when comparing agents that should see the same front camera, wrist camera and gripper reading. Otherwise the last message to arrive can silently change the input. For a different question — whether an agent itself tolerates unsequenced events — use the [raw event test](../codex-205-rua-sensor-arrival/README.md) instead. Do not silently sort one policy's inputs and leave another's unsorted.

## Integrate on the trusted host

Python 3.10+, standard library. These tiny byte strings illustrate the protocol, not an image format. The trusted capture service must verify dimensions, units, camera identity and apply all masks **before** producing immutable bytes and stamps.

```python
from scripts.vla_diag_rua_snapshot import Snapshot, Stamp

# Freeze before capture: permit late traffic from tick 220, but require 240 for every channel.
rule = Snapshot('episode-12', 'rgb-masked-v1', 240, ('front', 'wrist', 'opening'),
                allowed_ages=(0, 20))

def capture(sensor, tick, value):
    stamp = Stamp.capture(rule.episode, rule.profile, sensor, tick, value)
    return stamp, value

front = capture('front', 240, b'front-now')
wrist = capture('wrist', 240, b'wrist-now')
opening = capture('opening', 240, b'0.977')
old = capture('front', 220, b'front-before')

# Give the host the batch that arrived by the cutoff, not a live iterator waiting for more.
(receipt, payload), = rule.assemble([wrist, front, opening, old])
assert payload == (b'front-now', b'wrist-now', b'0.977')
(receipt, payload), = rule.assemble([wrist, opening, old])
assert payload is None and receipt.missing == ('front',)
```

* `allowed_ages` is an admission window, **not** a fallback order. By default the only allowed age is zero. `schedules=((20,20,0),)` explicitly selects both old cameras and current gripper, in declared channel order, for a registered sensor-age intervention. Freeze each profile and schedule before running. Never search the schedules for the most favorable available input.
* Send only a complete authorized `payload` to the policy, never the receipt, episode identity, roster or hidden outcome. If missing, follow the registered no-input policy and record coverage. Do not infer a physical failure, fetch another image beyond the cutoff or grant a new budget. `select` alone verifies metadata, **not bytes**. A stamp is an integrity check, not proof that an untrusted camera supplied honest data.
* A same-tick [frame cache](../../../scripts/vla_diag_rua_hybrid.py) may serve identical masked data to authorized readers. Exact duplicates are harmless; conflicting duplicates, changed bytes (even on unused messages), a different episode or access profile, future captures and unregistered channels invalidate the batch. Use unique episode IDs; the profile must include the permissions and interventions. Use a separate host clock for camera service, collection, validation, model waiting and actuation. This helper cannot enforce a deadline by itself.

## Exhaustive interface check, not an observed network failure rate

We used the [171 opening and camera histories](../codex-171-rua-handoff-freshness/README.md): 20 physical prefixes, each with a normal and a blocked continuation. Each history has six messages: three channels at two capture ticks. We first checked both sides of the [pilot](pilot.json), then the [remaining pairs](rest.json). There were no new policy calls or robot trials.

| Check | Result |
|---|---:|
| Complete delivery permutations | 40 × 720 = 28,800 |
| Matching packets across the four predeclared age schedules | 115,200 / 115,200 |
| Missing-current permutations withheld, one missing channel at a time | 14,400 / 14,400 |
| Last-arrived control: at least one stale channel on complete inputs | 25,200 / 28,800 |
| Last-arrived control: cameras from different ticks on complete inputs | 14,400 / 28,800 |

The stale count follows from the design: the last arrival per channel can be old or current, so only one of eight equally frequent combinations is all current. In the one-missing controls a last-arrived slot is always stale. The controls also compare actual content against the complete reference: all stale packets in this corpus had a byte difference somewhere. This is not guaranteed in general. A masked frame can be identical at two different times. In contrast to the rounded text seen in 205, we check original floating-point openings here.

## Recount

```sh
python experiments/shared/codex-206-rua-snapshot-assembly/card206.py
python -m unittest discover -s experiments/shared/codex-206-rua-snapshot-assembly
python scripts/vla_diag_rua_audit.py --fairness
```

The public recount needs NumPy and Pillow but no checkpoints, original images or simulator. It enumerates the metadata permutations on the recorded commitments. The original collection additionally verified the private image bytes. The tests exercise the byte path on small fixtures and a masked Hybrid cache, including identical contents at different capture ticks.
