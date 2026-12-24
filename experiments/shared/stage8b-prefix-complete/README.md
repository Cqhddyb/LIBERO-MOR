# Stage 8B - Prefix-Complete On-Manifold Repair

This directory is reserved for the preregistered Stage 8B execution artifacts.
The protocol is recorded in
[`2026-12-21-stage8b-prefix-complete.md`](../2026-12-21-stage8b-prefix-complete.md).

No result files are populated before the prefix-anchor implementation passes
unit tests and the remote simulation environment passes its import and physics
gate.

The 2026-12-22 same-provenance recheck is recorded in
[`preflight_2026-12-22.json`](preflight_2026-12-22.json). Both authorized
4090/5090 nodes were idle, but neither exposed the private Stage 8 mmap cache or
the two on-manifold pool manifests. This does not authorize a substitute run;
the registered arms remain pending until those inputs pass provenance and
holdout-isolation checks.


## 2026-12-24 recovery (supersedes the infrastructure status above)

The original inputs were recovered, not regenerated. See [the execution log](../2026-12-24-codex-030-benchmark-execution.md) and [hash receipt](inputs_2026-12-24.json). The two original manifests, collection summary and base/teacher checkpoints have historical pins. The allowed payload digests and cache indices are newly recorded. `prefix_inputs.py` checks the exact original index format and skips three opaque records by byte offset. Cache positions are **not** task numbers. Do not reuse these offsets on a different dataset. The episode end is exclusive, and the eligible set is exactly 4,995 start frames, not 4,995 independent demonstrations.

The original task-3 B counterfactual overlaps the exact prompt denylist. The only 8B evaluation entry point is `scoped_eval.py`; its selected CSV sections are pinned and the affected records are skipped. The complete registered denominator stays 256 diagnostics per arm. The permitted portion is 140/160 E0, 42/48 E1, 42/48 E4-static, plus all 185 clean. Never pass partial records to the historical complete-quartet scorer. `formal_gate` remains `null`, even if every observed episode succeeds. This is not permission to unseal anything.

```bash
# Private roots and original environments required. No checkpoint, data or raw actions in this repo.
python prefix_inputs.py --cache "$CACHE" --base "$BASE" --teachers "$TEACHERS" --original "$ORIGINAL" --out "$NEW_RECEIPT"
# One process per locked, verified GPU; repeat for the four exact keys in run_prefix_arm.ARMS.
python run_prefix_arm.py --cache "$CACHE" --base "$BASE" --original "$ORIGINAL" --inputs "$NEW_RECEIPT" --work "$WORK" --arm "$ARM"
# Fresh codex-020 gate logs and matched reference dependencies are required under the original project.
python scoped_eval.py precheck "$WORK"
python scoped_eval.py clean "$WORK" --arm "$ARM"
python scoped_eval.py diagnostic "$WORK" --arm "$ARM"   # or all four disjoint --part 0..3, never both
CUDA_VISIBLE_DEVICES='' python scoped_eval.py audit "$WORK"  # after all four arms
```

## Offline audit (02c)

`audit_receipts.py` validates four training summaries keyed by their **prefix output identities**. The trainer's internal names are the corresponding `onmanifold_*` recipes. Checkpoint digests are recomputed on the private node by `scoped_eval.verify_train`; checking the public receipt is not a new hash of any weights. The last loss is the mean over the last logged block of updates, not an evaluation metric. The training budget per arm is 128,000 exposures: 8,000 prefix anchors, 8,000 or 16,000 repair samples, and the balance from replay. Repeated frames do not count as independent examples.

```bash
python audit_receipts.py "$TRAINING_JSON"
# Only when the four-arm scoped CPU replay is complete:
python audit_receipts.py "$TRAINING_JSON" "$PARTIAL_REPLAY_JSON"
```

The second command reads the pinned historical CSVs, checks the training/replay binding and reports clean counts on the same tasks and doses. `clean_shortfall` measures distance to **146 hits** (146/185 = 78.92% after rounding; use the registered integer, not the historical label 78.78%). It is not a dual gate. `original_a_shortfall` is relative to 25/40. `done` on the clean suites is not the diagnostic strict endpoint. For each selected binary diagnostic, `count_bounds` is the range of possible total counts given the withheld conditions. It is not a statistical interval, a fill rule, or a joint guarantee. Lower collateral contact is preferable. Divide observed `strict20` by `followed` only if the latter is positive. No formal gate or candidate selection is emitted.

## Four-arm clean retention (740/740 episodes)

```bash
# From the repository root. No GPU, simulator, or private paths required.
D=experiments/shared/stage8b-prefix-complete
python "$D/clean_only.py"
```

[Training summaries](training_2026-12-24.json) · [Clean receipts and differences](clean_only.json) · [Preregistration](../2026-12-21-stage8b-prefix-complete.md)

Read each row as the previous on-manifold recipe **versus the same dose with prefix-only dev anchors** (one training seed). Clean uses the historical environment `done` criterion, not the diagnostic `strict` endpoint. There are 37 tasks × 5 initializations per arm, not 185 independent tasks. Differences count successes, not the number of individual episodes that flipped. `dev` and `3–6` below are slices of the **clean** object suite, not the E0/E1/E4 diagnostics.

| Recipe | Prior /185 | Prefix /185 | Δ hits | Δ dev /15 | Δ 3–6 /20 | Δ other suites /150 | Short of 146 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Drop 6.25% | 119 | 129 | +10 | 0 | +4 | +6 | 17 |
| Drop 12.5% | 126 | 134 | +8 | +2 | +1 | +5 | 12 |
| Swap E1 6.25% | 134 | 132 | −2 | 0 | −2 | 0 | 14 |
| Joint 12.5% | 131 | 129 | −2 | −2 | +4 | −4 | 17 |

**None meets the necessary clean threshold.** The highest count, 134/185, is 19 below R0 (153/185). In the two drop arms, gains are mostly outside the anchored dev tasks; those tasks score 0/15 and 2/15 respectively. Restricting the anchor sampler to early frames was not sufficient in this setting. This does not isolate a structural limitation, rule out all training remedies, or identify unobserved pretraining exposure. Even favorable missing diagnostic outcomes could not make these arms eligible. The incomplete formal gate remains null.

`clean_only.py --private-work WORK` checks the four completed jobs on the private host and emits a redacted receipt. The public checker reconstructs the counts and same-dose contrasts. It does not run physics. With a completed scoped audit, additionally pass `--replay PARTIAL_REPLAY_JSON` to check all four arrays and final checkpoint bindings against that report.

## Scoped diagnostic replay and sensitivity analysis

All **896 permitted** trajectories were replayed on CPU (160 arm × task × initialization groups). This covers 896 of the 1,024 registered requests. The 128 task-3 B requests were never sent, replaced or scored. Each arm contributes 140/160 E0, 42/48 E1 and 42/48 E4-static. E0 `original_A` is complete (40 per arm). The separate 740 clean episodes were checked against the clean receipts, not added to the replay count.

The table gives **observed counts**. Slashes in the E1 and E4-static columns separate measures, not rates; `other_run3` counts collateral contact, so lower is better.

| Recipe | E0 `original_A` /40 | E0 strict | E1 strict / relaxed | E4-static strict / regrasp / other_run3 | `strict20` of `followed`: E0, E1, E4-static |
|---|---:|---:|---:|---:|---|
| Drop 6.25% | 21 | 22 | 27 / 31 | 12 / 23 / 5 | 26 of 26, 31 of 31, 11 of 11 |
| Drop 12.5% | 26 | 26 | 29 / 30 | 14 / 26 / 3 | 26 of 26, 31 of 31, 14 of 14 |
| Swap E1 6.25% | 28 | 28 | 19 / 28 | 10 / 14 / 21 | 33 of 33, 29 of 29, 11 of 11 |
| Joint 12.5% | 27 | 27 | 30 / 31 | 19 / 26 / 5 | 28 of 29, 32 of 32, 19 of 19 |

Under the registered missing-count analysis, `k` observed hits and `m` withheld requests allow `[k, k+m]` hits on the original denominator. These are logical bounds, not confidence intervals, imputations or a joint test. In the joint arm, the lower bounds on E1 strict (30–36), E4-static strict (19–25) and regrasp (26–32) each exceed the corresponding same-dose historical count (28, 17 and 25 out of 48). The E4-static collateral range (5–11) includes the previous 6. Clean fell from 131 to 129, including 2 to 0 on the 15 dev conditions. Conversely, the swap-only arm cannot reach the previous E1 strict count (19–25 vs 27). Report repair, collateral contact and retention separately.

**Disposition:** no arm meets the necessary clean condition. Drop 6.25% also falls short of 25/40 on `original_A`. The full battery remains incomplete (`formal_complete=false`, `formal_gate=null`); do not combine these arms with the original 13-arm gate count. No Stage 9 candidate or unsealing. A single training seed cannot establish a data or architecture cause.

[Scoped replay counts](partial_replay.json) · [Same-dose bounds](sensitivity.json) · [Run log](../2026-12-24-codex-030-benchmark-execution.md)

```bash
# Repository root. Rebuild the published counts, not the private simulations.
D=experiments/shared/stage8b-prefix-complete
python "$D/clean_only.py" --replay "$D/partial_replay.json"
python "$D/audit_receipts.py" "$D/training_2026-12-24.json" "$D/partial_replay.json"
python -m unittest discover -s "$D" -p 'test_published_receipts.py'
```
