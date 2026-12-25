# Codex 035: VLA-Diag v2 full-process robustness manifests

## Scope

This step fixes and freezes the v2 specification layer for the全过程
robustness benchmark. It covers vision, language, proprioception, action and
environment perturbations, with explicit `s0` identity controls and a separate
held-out visual OOD manifest. It does not run a policy or add any rollout row.

The sealed `libero_object` tasks 7--9 are excluded before their BDDL or init
files are read. The legacy v1 `benchmark_manifest.json` remains byte-identical
and is not rewritten by this step.

## Checked-in artifacts

- `experiments/shared/vla-diag-v2-robustness/manifest_v2_core.json`
  - 37 tasks;
  - 26,640 specifications;
  - 18 core perturbation operators;
  - easy/medium/hard plus `s0` identity controls;
  - 6,660 `s0` rows.
- `experiments/shared/vla-diag-v2-robustness/manifest_v2_ood_l3c.json`
  - 37 tasks;
  - 5,920 specifications;
  - 4 held-out visual OOD operators;
  - 1,480 `s0` rows.

The exact hashes are emitted by:

```text
python scripts/verify_vla_diag_v2_manifests.py \
  --out experiments/shared/vla-diag-v2-robustness/manifest_gate_receipt.json
```

The receipt is specification-only: `physical_trials = 0`, `model_scores = 0`.
The next experiment must select a new model/task subset from these manifests,
run paired clean/perturbed rollouts, and independently replay the results. It
must not reuse the legacy v1 denominator or treat manifest generation as model
robustness evidence.
