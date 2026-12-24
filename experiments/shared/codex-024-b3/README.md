# B3 · Native-policy expansion audit

[Registration and deviations](../2026-12-23-codex-024-b2-b3-parallel-preflight.md) · [TBD aligned Gate](aligned/gate03_tbdvla.json) · [Molmo aligned Gate](aligned/gate03_molmoact2_libero.json) · [Separate B2 tool agent](../codex-024-rua/README.md)

The aligned Gates are not benchmark scores. The earlier two gate files per policy in the sibling folders are provenance checks only. The seven rows from the interrupted, cross-device pilot are excluded as a whole. A run must match the step 08 Gate hash and the observed device map, not just the GPU model string. Only step 08 can supply the two new cards. Do not add the agent to the native Core count.

## Recalculate the archived denominator on CPU

From the repository root, with Python and NumPy:

```sh
D=experiments/shared/codex-024-b3
python -m unittest discover -s "$D" -p 'test_*.py'
python "$D/audit_expansion.py" --verify "$D/historical" --historical
```

The [historical ledger](historical/ledger.json) is a compact score vector, not a trajectory dump. Each Core string is in frozen 560-ID order: `1` strict success, `0` strict failure, `-` non-consuming. Each track is in the frozen 39-ID subset order, with no omissions. The [audit](historical/audit.json) reports the full 4,135 applicable Core outcomes and 1,248 Pace outcomes. CPU replay verdicts for the **historical** data cover Core, not all four Pace tracks.

Public verification rechecks the manifest, card hashes, applicability, strict counts, dimension intervals, paired lockstep-to-Pace changes and leave-one-suite-out rank audit. It does not run physics, regenerate latency measurements, or independently check first-grasp labels. The private rebuild additionally checks the source episode IDs, scores, replay flags, telemetry and all original card fields. The original JAX Gate banners for π0.5 and pi0-fast say `CUDA_GPU`; the archived RTX 4090 label for those workers comes from run disclosure, not an automatic device probe. The original eight runs do not attest physical EGL co-location.

## Private run and release checks

The runner and fixed asset inventory are in [the policy directory](../vla-diag-multimodel-and-pace/). Use `run_multimodel_core_and_pace.py` with the registered `gate03`, `core560` and `pace3` modes. The two policy output directories under the private step root are `codex-024-b3-tbdvla` and `codex-024-b3-molmoact2`. Each model evaluates 560 Core episodes and 39 conditions × 4 tracks. For each mode shard by zero-based manifest index modulo the registered shard count: TBD 6/3 Core/Pace shards and Molmo 12/6, 27 total. Each GPU is locked before initialization and checked for other work. Both policy and renderer must map to the same physical 4090; the CPU replay subprocess has no visible CUDA devices or camera.

```sh
# Progress never exports a score table. It ignores only an unfinished last line.
python "$D/audit_expansion.py" --progress --step08 "$STEP08"
# Explicit historical-only rebuild from private logs; output must not exist.
python "$D/audit_expansion.py" --baseline "$OLD_RAW" --historical --export "$NEW_BASELINE"
# Only after all workers exited successfully. Never target the original tables.
python "$D/audit_expansion.py" --baseline "$OLD_RAW" --step08 "$STEP08" --export "$NEW_EXPORT"
python "$D/audit_expansion.py" --verify "$NEW_EXPORT"
```

The new cohort must have **5,255 applicable Core rows and 1,560 Pace rows**. All 1,432 added rows require exact CPU handover, terminal state and score parity. The audit rejects duplicate, missing and mis-sharded IDs, gate drift, mixed device routing, incomplete replay reports and physical-clock inconsistencies. It replays queue timing from unrounded-to-milliseconds worker values, including the final truncated hold. The frozen TBD contract declares 16/16; the export records that declaration but uses the checkpoint's actual 16/12. Molmo uses 10/10. Completed exports include separate cards, paired changes with suite-stratified source-task intervals, a ten-model rank audit, tables and figures. Recheck them before publication; partial results are not a leaderboard.
