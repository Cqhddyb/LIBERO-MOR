# B3 · Native-policy expansion audit

[Registration and deviations](../2026-12-23-codex-024-b2-b3-parallel-preflight.md) · [TBD aligned Gate](aligned/gate03_tbdvla.json) · [Molmo aligned Gate](aligned/gate03_molmoact2_libero.json) · [Separate B2 tool agent](../codex-024-rua/README.md)

The aligned Gates are not benchmark scores. The earlier two gate files per policy in the sibling folders are provenance checks only. The seven rows from the interrupted, cross-device pilot are excluded as a whole. A run must match the step 08 Gate hash and the observed device map, not just the GPU model string. Only step 08 can supply the two new cards. Do not add the agent to the native Core count.

## Results · 2026-12-24

[Ten-policy Core table](ten_policy/table1_multidim_capabilities.md) · [Paired 20 Hz table](ten_policy/table2_stage7_pace_closed_loop.md) · [Timing figure](ten_policy/figure5_stage7_pace_tradeoff.svg) · [Ten-policy audit](ten_policy/audit.json) · [TBD card](ten_policy/diagnostic_card_tbdvla.json) · [Molmo card](ten_policy/diagnostic_card_molmoact2_libero.json)

All 27 registered shards exited successfully. The two added policies produced 1,432 exact independent CPU replays over 480,480 control steps. For each policy, Lockstep reproduced the Core actions, terminal state hashes and scores on all 39 overlapping IDs. The ten-policy tables contain **5,255 applicable Core outcomes and 1,560 Pace outcomes**. Historical table rows are unchanged. `strict` means the goal was maintained without monitored finger contact over the final ten ticks; `strict20` is a separate follow-up measure, not the SR shown here.

| Added policy | Clean | Lockstep → Pace | Losses / gains | Δ pp [95% interval] | P50 / P95 ms | Starved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| TBD-VLA | 71/100 | 26/39 → 20/39 | 11 / 5 | −15.4 [−26.2, −2.8] | 250.2 / 316.0 | 27.9% |
| MolmoAct2-LIBERO | 85/100 | 32/39 → 6/39 | 26 / 0 | −66.7 [−76.2, −55.6] | 706.8 / 735.1 | 59.1% |

The ordering of these two models reverses between Lockstep and Pace. Compare **the same 39 IDs**, not Clean on 100 IDs against Pace on 39. Intervals are for each within-model paired change, stratified by suite and clustered over eight source tasks; they are not between-model tests. The deployment result applies to the registered implementations on RTX 4090, not an intrinsic limit of the architectures.

[Post-hoc matched slices](ten_policy/matched_context.json) show that Molmo's decline is not confined to the intervention: the 24 unperturbed conditions go from 23 to 6 successes, and the 15 displacement conditions from 9 to 0. Wrist blackout is a separate Core probe. On exactly the 40 matched conditions, Molmo goes from 36 to 2 successes and TBD from 26 to 3; these observations do not establish an internal mechanism.

## Verify the release on CPU

From the repository root, with Python and NumPy:

```sh
D=experiments/shared/codex-024-b3
python -m unittest discover -s "$D" -p 'test_*.py'
python "$D/audit_expansion.py" --verify "$D/historical" --historical
python "$D/audit_expansion.py" --verify "$D/ten_policy"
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

The new cohort must have **5,255 applicable Core rows and 1,560 Pace rows**. All 1,432 added rows require exact CPU handover, terminal state and score parity. The audit rejects duplicate, missing and mis-sharded IDs, gate drift, mixed device routing, incomplete replay reports and physical-clock inconsistencies. It replays queue timing from the original worker times before rounding to 0.001 ms, including the final truncated hold. The frozen TBD contract declares 16/16; the export records that declaration but uses the checkpoint's actual 16/12. Molmo uses 10/10. Completed exports include separate cards, paired changes with suite-stratified source-task intervals, a ten-model rank audit, tables and figures. Recheck them before publication; partial results are not a leaderboard.
