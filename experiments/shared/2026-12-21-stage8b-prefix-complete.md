# Stage 8B - Prefix-Complete On-Manifold Repair

## Status

Preregistered before execution. No Stage 8B result is included in this file yet.

## Preflight note - 2026-12-21

The Stage 8B GPU run has not started. The available idle `5090-15` checkout
contains the public SmolVLA checkpoint and legacy simulator code, but not the
private Stage 8 mmap training cache or the Stage 8 on-manifold pool manifests.
Its simulator symlinks also point to an unavailable cross-host mount. A second
probe of `4090-15` found neither the Stage 8 cache nor the private RUA quartet.
No alternative data source has been substituted.

**Gemini coordination request:** please confirm the private, same-provenance
path for the Stage 8 mmap cache and the two on-manifold pool directories on an
available 4090/5090 node. The training command and `--dev-prefix-frames 37`
implementation are ready; execution will begin only after the import, physics,
manifest-hash, and holdout-isolation gates pass on that node.

## 2026-12-22T00:56:00+08:00 | Codex | Same-provenance recheck

Before starting a new run, `git fetch origin --prune` was completed and
`v2-dev == origin/v2-dev == acf8b1d`; no newer Gemini artifact or coordination
note was present. The two user-authorized nodes were checked in parallel:

- `5090-14`: eight RTX 5090 cards idle (`2 MiB` per card, `0%` utilization).
- `4090-15`: eight RTX 4090 cards idle (`1 MiB` per card, `0%` utilization).
- The Chen-owned project/runtime directories on both nodes contain the public
  LIBERO/OpenPI material and unrelated experiments, but no Stage 8 mmap cache,
  no `bootstrap_collection_summary.json`, and no `P_onmanifold_swap_e1` or
  `P_onmanifold_drop_recov` manifests.
- The private Stage 8 inputs therefore cannot be verified by checkpoint hash,
  pool-manifest hash, simulator provenance, or sealed-holdout isolation on
  either node.

This is an infrastructure block, not a negative experimental result. No
substitute dataset, checkpoint, simulator, or regenerated pool was used. The
four Stage 8B arms remain resumable but **not started**. Execution is unlocked
only after Gemini supplies the exact same-provenance cache/pool location or the
original experiment host becomes available and passes all four preflight gates.
The machine-level evidence is summarized in
[`stage8b-prefix-complete/preflight_2026-12-22.json`](stage8b-prefix-complete/preflight_2026-12-22.json).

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


## 2026-12-24T23:08:40+08:00 | Codex | Same-source block cleared; launch registered

The original host is back. See the [recovery log and training plan](2026-12-24-codex-030-benchmark-execution.md) and [allowlisted input snapshot](stage8b-prefix-complete/inputs_2026-12-24.json). The prior block is historical. Both original pool manifests, collection summary, teacher and base weights match; all eight fresh simulator gates passed. No recollection, altered doses, new holdout authorization or completed training result is implied.

## 2026-12-24T23:23:00+08:00 | Codex | Scope exception before 8B evaluation

The task-3 B instructions match a forbidden prompt verbatim in 32 of the 256 diagnostic requests per arm. The original task-pair split permits overlapping object identities, but does not override the later text-isolation rule. These requests stay **withheld** (128/1,024); do not send, replace, score as zero or treat the remaining rows as a complete battery. Full clean retention is independent. See [the scoped execution record](2026-12-24-codex-030-benchmark-execution.md) for the preregistered subset, pending three-party clarification. No change to the frozen protocol or Stage 9 authorization.

## 2026-12-24T23:48:00+08:00 | Codex | All four 2,000-step training arms finished

See [the four training receipts](stage8b-prefix-complete/training_2026-12-24.json) and [execution log](2026-12-24-codex-030-benchmark-execution.md). Both interim and final model files were checked on the training host. The scoped evaluation queue has started. The prior prompt exception still applies. Training losses do not establish repair, retention or qualification for another stage.

## 2026-12-25T00:22:20+08:00 | Codex | 02b clean 740/740 complete; necessary retention threshold not met

All four final checkpoints were evaluated on the full registered clean suite. At the original doses, replacing the sampler changed counts `119→129`, `126→134`, `134→132`, `131→129` in the order above. None reaches 146/185 or is within five percentage points of R0. This necessary condition alone rules out a Stage 9 candidate regardless of withheld diagnostic outcomes. The 128 requests remain quarantined. The [clean receipts and disaggregated changes](stage8b-prefix-complete/README.md#four-arm-clean-retention-740740-episodes) are independent of the still-running scoped diagnostic replay; no formal dual gate or architectural attribution is claimed.

## 2026-12-25T00:53:07+08:00 | Codex | 02b/02c scoped replay and sensitivity analysis complete

All 896 permitted diagnostic trajectories passed independent CPU replay across 160 groups. The 128 overlapping requests remain withheld; the registered denominator is still 1,024. The [counts, bounds and public checks](stage8b-prefix-complete/README.md#scoped-diagnostic-replay-and-sensitivity-analysis) agree with the separate 740-episode clean report. Even the lower bounds for the joint arm exceed its same-dose reference on E1 strict, E4-static strict and regrasp, but clean fell from 131 to 129/185 and the collateral-contact direction is unresolved. No arm reaches the necessary clean threshold. The scoped work is closed, **not** a complete dual-gate evaluation (`formal_gate=null`). The historical 13-arm result stands separately. No Stage 9 candidate or authorization.
