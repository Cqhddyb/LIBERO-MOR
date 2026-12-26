# Codex 039: Pi0.5 OpenPI runtime compatibility and independent CPU replay

## Status

`complete`: the fixed `codex-037` paired pilot has a valid GPU attempt after
an explicit OpenPI compatibility shim, and its independent CPU/no-render replay
passed exactly. Attempts 0--2 remain recorded as infrastructure no-go evidence
and are not scores.

## Fixed experiment

- model: Pi0.5
- checkpoint: `/data/jingwen/vla/checkpoints/pi05/gc/gc_pi05_full_10000_h20ddp2_20261129/10000`
- task: `libero_spatial`, task `0`
- paired cell: `seed_index=0`, `init_state_id=47`
- conditions: one clean plus five fixed perturbations
- denominator: exactly 6 rollout rows
- host: H20-96-2, no user process stopped or moved
- manifest SHA-256: `aadbc3c9eb2987cc0401952967a65c5d0cb9e3f13e5a80fb160c89d491acb468`

No sealed `libero_object` task 7--9 is involved.

## Infrastructure findings

1. Attempt 0: missing package-relative LIBERO assets; all 6 rows invalid.
2. Attempt 1: assets fixed, but the pinned OpenPI runtime had no
   `pi05_libero` config; first row invalid before model execution.
3. Attempt 2: explicit `pi05_base` plus checkpoint-local `gc/norm_stats.json`
   loaded, but the base config's `FakeDataConfig` sent a string prompt into
   the PyTorch input tree; first row invalid. This is not a model failure.
4. The adapter now exposes `libero_compat=True`, which reuses OpenPI's own
   `SimVisionInputs` and model transforms, and `OPENPI_DATA_HOME` points to an
   already-present tokenizer cache. A one-step GPU smoke returned a finite
   7-D float32 action.
5. The evaluator now records a compact exact terminal MuJoCo state digest;
   the CPU/no-render replay compares terminal state and the independent
   `env.check_success()` result for all six valid rows. The replay mirrors the
   production evaluator's one-environment-per-task/condition grouping, because
   pruned init states do not contain controller-side `ctrl`/`act` reset state.

The compatibility shim does not change the checkpoint, manifest, prompt,
physics, action protocol, task, or denominator.

## Admission

Only a run with 6/6 `execution_valid=true`, 6/6 success-checker calls, exact
trace-to-result pairing, and CPU replay `mismatch_count=0` is eligible as the
paired pilot. A valid run with zero successes is retained as a real negative
result; it is not converted into an infrastructure failure.

## Attempt 4 admission

Attempt 4 is the admitted paired pilot:

- `execution_valid`: 6/6
- success-checker calls: 6/6
- successes: 0/6 (a valid negative result)
- episode length: 220/220 for every row
- independent CPU/no-render replay: `mismatch_count=0`
- terminal state exact: `true`
- success exact: `true`

The committed receipt is:

```text
experiments/shared/codex-039-pi05-openpi-compat/receipts/cpu_replay_attempt4_grouped.json
```

Its source-manifest SHA-256 is
`aadbc3c9eb2987cc0401952967a65c5d0cb9e3f13e5a80fb160c89d491acb468`, and
its results SHA-256 is
`3991261440b84a3aefced1c3a5e78cc4186e2d44b89a71c0a85c4bed96cf55f9`.
The pilot remains a separate paired robustness artifact; it does not update the
native VLA leaderboard or make a RUA claim.
