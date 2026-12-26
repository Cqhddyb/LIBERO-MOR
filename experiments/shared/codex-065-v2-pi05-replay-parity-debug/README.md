# Codex 065 · Pi0.5 replay parity debug

This experiment isolates the Codex 061 replay failure before any Codex 063
full-process rollout is admitted.  It compares the same action trace under:

1. the production-like `OffScreenRenderEnv` (`256x256`, camera observations);
2. the independent `ControlEnv` CPU/no-render replay (`1x1`, no camera obs).

The two modes use the same manifest entry, init state, seed, settle sequence,
multimodal schedule, and recorded actions.  The receipt records the first
physical divergence after settle or after an action, not merely the terminal
success flag.  It does not change Codex 061's receipt and creates no benchmark
score.

## Required rows

The default debug set contains:

- one clean row whose Codex 061 replay passed (`libero_object`);
- one failed `libero_goal` motion-blur row;
- one failed `libero_10` motion-blur row.

For perturbed rows the companion perturbation rows in the same task group are
also replayed to preserve the production `PerturbationSchedule` ordering.

## Run on a remote checkout

```bash
python3 experiments/shared/codex-065-v2-pi05-replay-parity-debug/parity_debug.py \
  --results /data/chenqihang/vla-diag-work/codex061-h20-96-1/results/codex061_pi05_multisuite_paired.jsonl \
  --trace-root /data/chenqihang/vla-diag-work/codex061-h20-96-1/traces/codex061_pi05_multisuite \
  --manifest experiments/shared/codex-061-v2-pi05-multisuite-robustness/subset.json \
  --source-manifest experiments/shared/vla-diag-v2-robustness/manifest_v2_core.json \
  --libero-root /data/chenqihang/vla-diag-work/LIBERO-MOR/libero/libero \
  --out /data/chenqihang/vla-diag-work/codex061-h20-96-1/results/codex065_replay_parity.json \
  --render-gpu-device-id 7
```

The command is diagnostic only.  A nonzero exit code means the two environment
modes diverged; it is not a model failure or an admission result.

## Admission boundary

Until `mismatch_count == 0`, `terminal_state_exact == true`, and
`success_exact == true` are established for the relevant production path,
Codex 061 remains non-admitted and Codex 063 must not be run.

`libero_object` tasks 7--9 remain sealed and are never selected.

## Result and root cause

The first three-row diagnostic initially reproduced two mismatches.  The
physical divergence was caused by the replay process omitting the production
policy-runtime seed boundary (`mrb-policy-seed-v1`) before `env.reset`, not by
the camera/no-render distinction.  The fix is implemented in
`experiments/shared/codex-039-pi05-openpi-compat/replay_cpu.py`: it restores the
recorded policy-name/task-key seed for Python, NumPy, and an already-loaded
Torch runtime before each replay episode.

After the fix:

- the selected clean/object, goal/motion-blur, and 10/motion-blur parity cell
  is `3/3` exact (`mismatch_count=0`, terminal and success exact);
- the complete Codex 061 twelve-row CPU replay is exact (`12/12`,
  `mismatch_count=0`);
- the Codex 061 aggregation is `admitted` with 12 rows.

The corresponding receipts are checked in under `evidence/`.  This admission
only repairs execution/replay provenance.  Codex 061 still has no independently
recorded strict/strict20/relaxed/weak outcomes, so those fields remain
`not_recorded` rather than being inferred from the rollout `success` flag.
