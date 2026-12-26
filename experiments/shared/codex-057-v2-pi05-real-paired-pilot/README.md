# Codex 057 · real Pi0.5 paired robustness pilot

This experiment is the first **real-weight** execution of the frozen Codex 054
paired cell.  It does not change the v2 manifest or the six-rollout denominator.
The purpose is to replace the previous mock pipeline smoke with a public
OpenPI `pi05_libero` checkpoint and retain enough provenance for independent
CPU/no-render replay.

## Frozen denominator

- one clean control plus five perturbations;
- `libero_spatial`, task `0`, `seed_index=0`, `init_state_id=47`;
- severity `easy`;
- perturbations: `motion_blur`, `paraphrase`, `proprio_sensor_noise`,
  `action_delay`, `object_dynamics`;
- source manifest SHA-256:
  `ce107f07ee20755d3e05bf27b9b7dcbd066fa3dc6339e11c3067f5fc79f86173`;
- subset schema is `vla-diag-v2-paired-pilot-subset-v2`.

## Admission rule

A rollout is not a benchmark result until all six rows have `execution_valid`,
matching action traces, exact source-manifest provenance, and a passing
CPU/no-render replay.  `NC`, `not_run`, and `invalid` are retained as explicit
states and are never converted into zero success.

This experiment must remain separate from the historical converted PyTorch
Pi0.5 results.  The checkpoint provenance records the public JAX checkpoint,
OpenPI revision, configuration, runtime, and file inventory.

## Run and replay

The remote launch uses `scripts/evaluate_vla.py` with `--condition paired` and
`--max-episodes 5`; this produces six rows because the evaluator adds one
paired clean control.  The CPU replay uses the same frozen subset and its
source manifest, with `CUDA_VISIBLE_DEVICES` empty.  The replay helper accepts
all `vla-diag-v2-paired-pilot-subset-vN` revisions while retaining the SHA gate.

## Status

`admitted_evidence` after the public JAX checkpoint, six real rows, and CPU/no-render replay were attached under `evidence/2026-12-26-h20-96-3/`.  The pilot is still not a full Diagnostic Card: the rollout evaluator did not emit independent `strict`, `strict20`, `relaxed`, or `weak` fields, so those states remain `not_recorded` rather than being imputed from `success`.

## Reproducible pipeline script

The tracked `run_pilot.sh` performs provenance, real rollout, CPU replay and
aggregation in that order.  It refuses partial checkpoints and refuses to
overwrite any existing artifact.  Example on the remote host:

```bash
ROOT=/data/chenqihang/vla-diag-work/LIBERO-MOR \
CHECKPOINT=/data/chenqihang/vla-diag-work/openpi-data/openpi-assets/checkpoints/pi05_libero \
OPENPI_REPO=/data/chenqihang/vla-diag-work/openpi \
OPENPI_PYTHON=/data/chenqihang/vla-diag-work/openpi-venv/bin/python \
OPENPI_DATA_HOME=/data/chenqihang/vla-diag-work/openpi-data \
CUDA_DEVICE=5 \
bash experiments/shared/codex-057-v2-pi05-real-paired-pilot/run_pilot.sh
```

The live run may use an equivalent wait wrapper when the public checkpoint is
still downloading; the tracked script is the authoritative non-waiting
pipeline after the directory is complete.
