# Codex 045: RoboTwin 2.0 environment smoke for VLA-Diag extension

## Relation to the frozen plan

This is a non-scoring continuation of Codex 043's RoboTwin adapter admission
contract. It does not modify `EXPERIMENT_PLAN.md`, the LIBERO frozen
denominator, or any native VLA table. It only verifies that the official
RoboTwin environment can be created on an allowed server before a real policy
is connected.

## Intended scope

- official RoboTwin revision `11702113eb0ef07d57222e2de88770d020b925c5`;
- official XPolicyLab revision `e17e8b0934d193374a1aa16d90c9f0c64ca46d2e`;
- task `lift_pot`;
- task configuration `demo_clean`;
- seed `100000` (the runner's seed for benchmark seed 0);
- one environment reset, observation extraction, current-state qpos no-op
  action, and independent task-check call.

No model checkpoint, policy server, or official success result is used.

## Preflight result — 2026-12-26 10:45 UTC+8

On a non-excluded H200 server, the following gates passed:

1. `scripts/test_render.py` returned `Render Well`.
2. `scripts/eval_policy_xpolicylab.py --help` imported the official runner and
   exposed its task/policy/server arguments.
3. `lift_pot` + `demo_clean` scene creation completed.
4. `get_obs()` returned the official observation dictionary with
   `observation`, `pointcloud`, `joint_action`, and `endpose` fields.
5. The current joint state was replayed as one finite 14-dimensional `qpos`
   action; the environment advanced exactly one action step and closed cleanly.
6. The task checker was callable and correctly returned `false` for the initial
   no-op state. This is an expected negative smoke result, not a policy score.

Additional asset state:

- `assets/objects/objaverse/list.json` is present;
- `assets/embodiments/` is present;
- `assets/background_texture/` is not present, so randomized-background runs
  are not admitted by this record;
- the smoke emitted a non-fatal `pytorch3d`-missing warning, so point-cloud
  dependent policy paths still require a separate dependency gate.

## Evidence boundary

```text
physical_policy_trials = 0
official_eval_success_claimed = false
vla_diag_scores = 0
native_vla_leaderboard = false
sealed_libero_object_tasks_7_9_touched = false
```

The environment is now ready for a policy-server smoke, but no RoboTwin task
is considered benchmark-complete until the six Codex 043 gates pass:
independent VLA-Diag checker, strict/relaxed/weak card, perturbation replay,
CPU/no-render replay, and separate official-result accounting.

`ENV_SMOKE_PASSED; POLICY_PENDING; PHYSICAL_TRIALS=0`
