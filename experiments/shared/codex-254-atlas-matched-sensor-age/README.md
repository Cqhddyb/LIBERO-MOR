# Does an old observation change the next command?

[Registration](../2026-12-29-codex-254-atlas-matched-sensor-age.md) · [schedule](plan.json) · [original command commitments](references.json)

`python experiments/shared/codex-254-atlas-matched-sensor-age/plan254.py` reconstructs the assignment and checks the original control receipts. `python -B -I -m unittest discover -s experiments/shared/codex-254-atlas-matched-sensor-age` tests the [wrapper](../../../scripts/vla_diag_atlas_age.py) on synthetic inputs. Python 3.10+ and NumPy; no simulator, GPU or weights for these checks. **A schedule is not evidence of a rollout.**

For a trusted Atlas `Client`, wrap a single episode with `ExpiredOnce(client, mode, trial.prompt)` before passing it to `vla_diag_atlas_session.episode`. Pass the exact returned 280 × 7 float32 commands to `wrapper.finish(commands)`. Retain the returned per-request commitments, native block and delivery evidence. The underlying client receives no task IDs, timestamps, mode or hidden states. The episode driver, not the policy, owns the reference and judge. Use a fresh wrapper each time.

The 61st and 121st ticks are common decisions for both 10- and 12-step controllers. Reuse the actual reading **before** step 61, on only the request before step 121. Copy `external`, `wrist` or `eef_y` from the same trajectory. Never change the environment, deliver an extra query or mask the original array in place. Fresh readings resume on the next native request, not after equal time. This 3 s stressor is distinct from same-tick camera reuse, ordinary latency and a locked actuator.

Distinguish bytes on the wire, the float32 worker input, the issued action block and subsequent task events. For example, two float64 Y readings can produce different requests but the same float32 input. Even a changed worker input does not prove that the model used it. For each start and controller, check all three arms against their own historical prefix, then compare the fresh packet at the trigger across arms. The two policies need not visit the same state by that point.

The design reuses 63 complete pairs out of 68 assigned starts. They cover 63 object graphs in four workspaces and only 25 different instruction strings. Each of the 126 original command streams is a single shared control, not three. Do not score incomplete panels, reinterpret missing cases as failures, infer an architecture cause, or combine these results with a supervisor's skill-selection accuracy.
