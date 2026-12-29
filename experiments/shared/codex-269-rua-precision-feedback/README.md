# Did feedback preserve success when the command channel changed?

[Registration](../2026-12-29-codex-269-rua-precision-feedback.md) · [Original continuous paths](../codex-139-rua-clean-rebuild/README.md) · [Live servo over the changed channel](../codex-142-rua-command-fidelity/README.md) · [New frozen paths](plan.json.gz) · [Results](card.json) · [External host / 中文接入](portable.md)

**There was no lost reference success for feedback to restore.** With the same fixed skill, even the original requests played through either changed channel preserved the strict result on every path. A changed feedback command does not by itself show a rescued task. Nor does this control establish equivalence for a learned policy.

| Panel | Levels per motion axis | Continuous | Frozen requests, changed channel | Live servo, changed channel | Strict patterns `111` / `000` | Restoration rate |
|---|---:|---:|---:|---:|---:|---|
| Development, 1 layout | 255 | 12/16 | 12/16 | 12/16 | 12 / 4 | Not estimable |
| Development, 1 layout | 15 | 12/16 | 12/16 | 12/16 | 12 / 4 | Not estimable |
| Transfer, 4 layouts | 255 | 48/64 | 48/64 | 48/64 | 48 / 16 | Not estimable |
| Transfer, 4 layouts | 15 | 48/64 | 48/64 | 48/64 | 48 / 16 | Not estimable |

These ties are not cancellations as in [the learned command recordings](../codex-268-rua-motion-channel-factorial/README.md). All three paths had the same result on each branch, including for tolerant success. Stable grasp was observed throughout this panel and there were no runs of three consecutive ticks of robot contact with bystanders. This is not a test of full-body actions or a claim about other precisions.

**The choice after hand-back mattered.** For each precision, at tick 240 the target was in two-finger contact on 16/16 blocked versus 0/16 normal transfer routes. The two alternative tails share that observation and we count it once. On blocked release, simple withdrawal scored 0/16; opening again before withdrawal scored 16/16. Both normal tails scored 16/16. These results held even for the frozen requests. The task here is forced execution: no planner selected a tail, and no declaration was scored. Report separately whether a system chose a suitable intervention and whether a given controller could execute it.

**A changed request need not reach the robot on that tick.** In every transfer pair the first numeric difference in pre-transport requests (live versus frozen) was at tick 2. At 255 levels the first corresponding wire difference was tick 4 for 8 paths and tick 5 for 56. At 15 levels it was tick 8 for all 64. These are tick indices, not wall-clock delays. Both streams pass through the same integer codec and only the six motion channels are changed. The underlying OSC controller remains active on every path.

## Design and provenance

One layout has four prescribed routes, each with normal or blocked release and two prescribed tails. Never treat these as independent layouts. Compare three outcomes, in order:

1. **Reference.** Original continuous servo from the rebuilt bank (80 historical branches).
2. **Frozen.** Use that same stream of 280 pre-transport requests; quantize motion, never the gripper. Apply the same release fault after transport on ticks 221–240 if assigned. This is the only new arm: [8 pilot](pilot.json.gz) + [152 remaining](rest.json.gz) paths across both precisions. Each was checked in another headless process against the applied-command and post-step state stream commitments and the physical events. No rendering, policy call or change to the original schedule.
3. **Feedback.** Reuse the 160 matched live servo controls with the same transport. Unlike the frozen arm, the servo can react to the current observation. Do not subtract requests on these diverging trajectories to estimate transmission error; compare each request to its own wire output.

The live outcomes were already public at registration. The question was whether freezing the controller's requests would expose a loss hidden by feedback. A restoration (`101`) is a subset of reference successes lost under frozen transport (`100` + `101`); divide only when that denominator is nonzero. Always report the other patterns, particularly `110` and `001`.

## Independent checks

From a checkout with Python 3.10+, the first two commands need only the standard library. The next two also need NumPy. The last command tests the public counters in the wider Hybrid suite. These checks do not rerun the simulator or authenticate a new host.

```sh
D=experiments/shared/codex-269-rua-precision-feedback
python -B -I -S "$D/independent269.py"
python -B -I -S "$D/bundle269.py" RUA-Feedback-269.zip
python -B -I "$D/card269.py"
python -B -I -m unittest discover -s "$D"
python -B scripts/vla_diag_rua_audit.py --fairness
```

The [offline kit](portable.md) contains 13 files (328,274 bytes), SHA-256 `d1e9b346408b1c25f7ee94ac75a2084c195f43c4fdc1f3f46b018103ec8207d0`. Use a fresh output path. For your own paired command streams, use [compare_wires](../../../scripts/vla_diag_rua_feedback.py) with the original float32 requests, frozen decoded commands, feedback requests, feedback decoded commands and mode `q127` or `q7`. It checks the expected codec, gripper bits and timing of the first changes. It does not check the actuator or the veracity of a task outcome.
