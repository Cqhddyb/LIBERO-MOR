# Codex 089 · Stage 8B same-provenance recheck

## Decision

The 2026-12-24 Stage 8B receipts are internally consistent, but a receipt is
not proof that the underlying mmap/cache, repair-pool payloads, checkpoint and
runtime are still present on a usable node. This experiment performs a fresh
host-inventory comparison and remains fail-closed until every same-provenance
unlock is verified.

The recheck does **not** train, evaluate or touch sealed `libero_object` tasks
7–9. It only decides whether a later Stage 8B run is allowed to start.

## Required unlocks

1. local copies of the pinned `inputs_2026-12-24.json`,
   `training_2026-12-24.json`, `sensitivity.json`, `partial_replay.json` and
   `bootstrap_collection_summary.json` match the fresh host inventory;
2. actual `P_onmanifold_swap_e1` and `P_onmanifold_drop_recov` payloads are
   present and match their manifest/file/teacher hashes;
3. the base checkpoint is present and matches `base_sha256`;
4. simulator/runtime revision is identified and hash-bound;
5. holdout isolation is verified;
6. the formal Stage 8B gate is complete and passed.

The public receipts currently prove only item 1. The 5090-15 inventory collected
on 2026-12-27 found the summary/manifest receipts but no payload/checkpoint/
runtime files in the searched work tree, and all eight 5090 GPUs were busy.
Therefore the result is intentionally:

```text
status = blocked_same_provenance_inputs
run_authorized = false
substitute_inputs_used = false
sealed_holdout_touched = false
```

## Run

```powershell
python experiments/shared/codex-089-stage8b-same-provenance-recheck/stage8b_same_provenance_recheck.py `
  --inputs experiments/shared/stage8b-prefix-complete/inputs_2026-12-24.json `
  --training experiments/shared/stage8b-prefix-complete/training_2026-12-24.json `
  --collection experiments/shared/stage8-smolvla-onmanifold-bootstrap/bootstrap_collection_summary.json `
  --sensitivity experiments/shared/stage8b-prefix-complete/sensitivity.json `
  --partial-replay experiments/shared/stage8b-prefix-complete/partial_replay.json `
  --remote-inventory artifacts/benchmark/codex-089/stage8b_host_inventory_2026-12-27.json `
  --out artifacts/benchmark/codex-089/stage8b_same_provenance_recheck_v1.json
```

Only a receipt with `status=passed_same_provenance` and
`run_authorized=true` may unlock the actual `--dev-prefix-frames 37` run.

## Verify

```powershell
python -m unittest discover `
  -s experiments/shared/codex-089-stage8b-same-provenance-recheck `
  -p "test_*.py" -v
```
