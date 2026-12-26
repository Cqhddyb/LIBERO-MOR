# Codex 068 · Pi0.5 lexical language generalization

## Purpose

Run the first **real-weight** language-generalization extension after Codex 063:
Pi0.5 is evaluated on the same init-state cell with the original instruction
(clean control) and the v2 `paraphrase/easy/seed_index=0` instruction variant.

This is deliberately an extension and does not modify the frozen P0 manifest or
Table 1–3 denominators.

## Frozen selection

- `libero_spatial`, `libero_object`, `libero_goal`, `libero_10`;
- source task IDs `0, 1, 2` in each suite (12 source tasks);
- one `paraphrase/easy/seed_index=0` entry per source task;
- evaluator-generated paired clean control for each entry;
- 24 total rollouts, with shared BDDL/init state/policy seed within each pair;
- `libero_object` tasks 7–9 remain untouched.

## Important selector boundary

The rollout **must use the selector**
`subset_pi05_language_paraphrase_v1.json` against the original frozen
`manifest_v2_core.json`:

```bash
python scripts/evaluate_vla.py \
  --manifest experiments/shared/vla-diag-v2-robustness/manifest_v2_core.json \
  --subset-spec experiments/shared/codex-068-v2-pi05-language-paraphrase/subset_pi05_language_paraphrase_v1.json \
  --condition paired --max-episodes 12 --modalities language
```

The selector preserves the original v2 global `episode` IDs.  A first local
extension manifest with reindexed episode IDs was useful for schema validation,
but its rollout/replay pair produced `terminal_state_exact=false` on all 24
rows despite `success_exact=true`; it is therefore not admitted.  The source
selector is the corrected replay boundary and is required for the next retry.

## Verification

```powershell
python experiments/shared/codex-068-v2-pi05-language-paraphrase/build_language_manifest.py
python experiments/shared/codex-068-v2-pi05-language-paraphrase/build_language_subset.py
python -m unittest discover `
  -s experiments/shared/codex-068-v2-pi05-language-paraphrase `
  -p "test_*.py" -v
```

The evaluator must record the original and perturbed instruction, paired state,
policy seed, runtime and checker provenance.  Observed `env.check_success()` is
not a strict score; strict/strict20/relaxed/weak remain null until an
independent checker and replay receipt are attached.

## Remote audit history

- Initial launch without `LEROBOT_ROOT`: `0/24` execution-valid; archived as a
dependency preflight failure, not a score.
- Retry 1 with the pinned LeRobot checkout: `24/24` execution-valid and
`24/24` observed success. CPU replay returned `success_exact=true` but
`terminal_state_exact=false` and `mismatch_count=24`; this evidence remains
unadmitted and must not be reported as a benchmark result.
- Retry 2 will use the source selector above and a fresh output directory.

## Reproducible retry runner

`run_pilot.sh` is the fail-closed source-selector launcher for the next real
rollout. It uses the original v2 manifest plus
`subset_pi05_language_paraphrase_v1.json`, preserves source episode IDs, refuses
to overwrite receipts, runs CPU/no-render replay, and invokes
`aggregate_language_paraphrase.py` only after the replay gate passes.

```bash
ROOT=/path/to/LIBERO-MOR \
CHECKPOINT=/path/to/pi05_libero \
OPENPI_REPO=/path/to/openpi \
OPENPI_PYTHON=/path/to/python \
OPENPI_DATA_HOME=/path/to/openpi-data \
CUDA_DEVICE=0 \
experiments/shared/codex-068-v2-pi05-language-paraphrase/run_pilot.sh
```

The runner emits evidence-only output. It will not create a strict benchmark
score because the independent physical checker is not part of this extension
yet.
