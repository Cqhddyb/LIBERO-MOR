# Stage 8B - Prefix-Complete On-Manifold Repair

## Status

Preregistered before execution. No Stage 8B result is included in this file yet.

## Purpose

Stage 8 showed that policy-generated repair actions are on the SmolVLA action
manifold and improve unseen diagnosis, but all four full-parameter arms failed
the clean-retention gate because the repair data began only after `t=36` or
`t=130`. The next test isolates the suspected missing factor: early home-pose
prefix coverage under the same `dev 0-2` instructions.

The causal question is:

> With the Stage 8 on-manifold repair pools, does replacing the uniformly
> sampled dev anchor with an early-prefix-only dev anchor recover clean
> execution without removing the observed cross-task repair gain?

This is a minimal intervention. The base checkpoint, repair pools, repair
doses, optimizer, seed, step budget, evaluation battery, and holdout policy are
unchanged from Stage 8. Only the one-frame dev anchor sampler changes from all
dev frames to the first `37` frames of each dev episode.

## Isolation and provenance

- Backbone: `lerobot/smolvla_libero`.
- Full-parameter fine-tuning (`402.7M` trainable parameters).
- Training tasks: official `dev` tasks `0-2` only for the prefix anchor and the
  existing Stage 8 on-manifold repair pools.
- Diagnostic evaluation: tasks `3-6` only.
- Reserved holdout tasks `7-9` remain sealed: zero reads, renders, prompt
  strings, training samples, and evaluation rollouts.
- Existing Stage 8 manifests are reused by SHA-256; no new scripted oracle
  action labels are introduced.
- The prefix anchor is drawn only from frames `0..36` of the existing official
  human demonstration episodes. It is not concatenated with recovery tails, so
  no artificial transition is created across the handoff/drop boundary.

## Arms and exact batch allocation

All arms use `2,000` steps, global batch `64`, the Stage 8 learning-rate
schedule, and the same seed `60500`. The one dev-anchor micro-batch remains in
place; only its eligible frame set changes.

| Arm | clean micro-batch | dev prefix anchor | Stage 8 repair pool(s) | repair fraction |
| --- | ---: | ---: | --- | ---: |
| `prefix_drop_6p25` | 14 | 1 | `P_onmanifold_drop_recov` x 1 | 6.25% |
| `prefix_drop_12p5` | 13 | 1 | `P_onmanifold_drop_recov` x 2 | 12.5% |
| `prefix_swap_e1_6p25` | 14 | 1 | `P_onmanifold_swap_e1` x 1 | 6.25% |
| `prefix_joint_swap_drop_12p5` | 13 | 1 | `P_onmanifold_swap_e1` x 1 + `P_onmanifold_drop_recov` x 1 | 12.5% |

The four arms are exact paired comparisons to the four Stage 8 arms. No arm is
accepted as a Stage 9 candidate unless it passes both the clean-safe and the
unseen-repair gates already registered in the Stage 8 protocol.

## Acceptance gates

1. **Clean-safe gate:** overall clean retention is at least `146/185` (`78.78%`)
   and no worse than `5.0 pp` below `R0_ctrl`; `E0 original_A` has no collapse.
2. **Unseen repair gate:** the relevant `E1` and/or `E4-static` strict,
   regrasp, and collateral-contact thresholds from Stage 8 are met on tasks
   `3-6`.
3. **Integrity gate:** all trajectories pass the independent CPU replay
   verifier; no sealed task or prompt is touched; all manifests and checkpoint
   hashes are recorded.

## Execution and recovery

- Run on idle RTX 5090 cards on `5090-15`; do not use Pro6000D without explicit
  confirmation.
- One arm per GPU process where possible; leave other users' processes alone.
- Write checkpoints at step `1000` and on `SIGTERM`; restart with `--resume`
  after preemption or host interruption.
- Before each run, fetch `origin/v2-dev` and check for Gemini updates. Publish
  the plan first, then append results and push a separate result commit.

## Interpretation

- If clean retention recovers while unseen repair stays positive, Stage 8's
  failure is a prefix-coverage confound and the benchmark should expose both
  action-manifold alignment and temporal state-distribution coverage.
- If clean retention does not recover, the benchmark has evidence that
  on-manifold action labels alone are insufficient even after early-prefix
  coverage, supporting a stronger diagnosis involving representation drift or
  supervision conflict.
- A negative result is retained and reported; no gate or scoring rule will be
  changed after seeing the outcomes.

