# Codex 046: RoboTwin FastWAM single-task policy-server pilot

## Status

`planned` · 2026-12-26 (UTC+8) · no policy episode started

## Purpose

Codex 045 established that the official RoboTwin `lift_pot` environment can
reset, expose observations, execute one finite qpos action, and close on an
allowed server. This step connects one released RoboTwin WAM checkpoint through
the official XPolicyLab policy-server protocol. It is a policy/runner pilot,
not yet a VLA-Diag benchmark result.

## Fixed setup

- benchmark: official RoboTwin 2.0;
- task: `lift_pot`;
- config: `demo_clean`;
- official RoboTwin revision:
  `11702113eb0ef07d57222e2de88770d020b925c5`;
- official XPolicyLab revision:
  `e17e8b0934d193374a1aa16d90c9f0c64ca46d2e`;
- policy: FastWAM released RoboTwin checkpoint, with checkpoint and dataset
  statistics hashed before launch;
- one policy-server process and one environment client episode;
- seed 0 / runner seed 100000;
- action type `qpos` unless the checkpoint contract rejects it;
- only an allowed server and an actually free GPU are eligible.

## Admission and evidence

The pilot may run only after:

1. checkpoint/config/action-dimension preflight passes;
2. policy server health and client handshake pass;
3. one bounded episode trace is saved;
4. official `eval_success` is recorded separately;
5. VLA-Diag independent checker and no-render/CPU replay are attempted;
6. the result explicitly remains outside the native VLA leaderboard unless all
   RoboTwin adapter gates pass.

A server with unrelated active processes must not be stopped or overcommitted.
The evaluator does not use the official task scorer as VLA-Diag strict success.
No `libero_object` task 7--9 is accessed.

## Stop conditions

Stop before an episode if the checkpoint cannot be loaded, the action contract
is ambiguous, the server is not healthy, or the selected GPU is not free. A
failed or zero-success pilot is retained as a negative/preflight result; do not
change the task, seed, config, checker, or denominator to obtain a positive
result.

## Expected artifacts

The public repository receives only a hashed manifest, command/config receipt,
and a concise result record. Checkpoints, videos, private paths and raw traces
remain outside Git.

`PLAN_REGISTERED; POLICY_TRIAL_PENDING; PHYSICAL_TRIALS=0`
