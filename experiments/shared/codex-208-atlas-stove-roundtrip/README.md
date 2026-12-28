# When doing nothing satisfies the final predicate

[Registration](../2026-12-28-codex-208-atlas-stove-roundtrip.md) · [Roster](plan.json) · [Stop record](stopped.json) · [Standalone judge](../../../scripts/vla_diag_atlas_cycle.py)

**Stopped at the first numerical warning. No complete pilot or panel score.** A stove starts off and the instruction is to switch it on and then off. Its native BDDL goal describes only the last state. A passive arm meets that goal without doing the task. The scheduled opposite direction was never reached. This is a physical judge control, not a policy evaluation.

| First two starts, each separately | End off, last 10 | First operation verified | Return operation verified | Verified cycle | Grants returned with time left / at final tick |
|---|---|---|---|---|---|
| Direct passive | yes | no | no | no | 0 / 0 |
| Switch, then direct hold | no | yes | no | no | 1 / 0 |
| Switch, then reverse | yes | yes | yes | yes | 1 / 1 |

Main table and kitchen each exhibited the pattern above. Within each start the two active arms shared exactly the same commands and states through tick 280. Their first stable on run ended at tick 150. The reverse arm completed its first three consecutive off samples at local tick 164 of the second half (global 444). These are two related positive controls, not independent estimates of a population rate. The unscored controller uses privileged geometry. It is not an available RUA skill.

On the study table the passive motion was replayed but its group did not finish. The first active arm then triggered a DOF 0 acceleration warning in the trusted physics step. The printed simulator time is not a latency measurement. No primary or replay was sealed for that arm. No cabinet exists in these scenes; a warning does not identify a shared cause with [earlier cabinet scenes](../codex-156-atlas-actuated-quartets/README.md). Of 72 planned branches, six belong to complete triples, one is an unpaired replay, one was interrupted and 64 were not issued. The runner is closed; no replacement program or resubmission. Only the first two matched triples may be exported for judge checks.

## Recount and evaluate your own event log

From the repository root (Python 3.10+ and NumPy for archive checks; the standalone judge requires only the standard library):

```sh
D=experiments/shared/codex-208-atlas-stove-roundtrip
python "$D/card208.py" --export new-controls
python -I -S scripts/vla_diag_atlas_cycle.py 0 new-controls/0.json --controls
python -m unittest discover -s "$D"
# For a single new external episode, without the three controls:
python -I -S scripts/vla_diag_atlas_cycle.py 1 my-events.json
```

Supply the initial state (`0` off or `1` on), and a JSON object with four fields. The **trusted evaluator**, not a model or tool, must produce these from the same episode. In controls mode supply three such objects under `passive`, `once`, `cycle`.

- `truth`: 560 characters, one per control tick at 20 Hz, after the step. `0` means angle below 0 rad, `1` at least 0.5 rad, `-` neither. A native success flag alone cannot supply this trace.
- `contacts`: 560 digits, each an OR of robot contact bits: 1 moving switch, 2 bystander, 4 other external contact. A clear tick is `0`. Sample at control boundaries, not all simulator substeps.
- `max_mm`, `max_deg`: maximum bystander translation and change of the world vertical in the object frame relative to the handover. The rule permits up to two bystander-contact ticks, 10 mm and 10°.

In each 280-tick half, require contact with the moving part by the onset of the first three consecutive desired samples, and an externally contact-free final ten ticks in the desired state. Both halves plus the bystander check are required. A grant returning normally cannot substitute for physical evidence. `--controls` checks the event-level negative and positive controls, not the provenance of the logs. [The archive audit](card208.py) additionally checks the reset, command and state prefix, grants and replay bindings; it cannot simulate physics from hashes. No images, policy calls or deployment timings here.
