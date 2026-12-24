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
