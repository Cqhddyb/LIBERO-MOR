# Change the requested object, not the physical start

[Plan and limits](../2026-12-31-codex-346-core-stage-targets.md) · [Eligibility](eligibility.json) · [Crossed outcomes](transfer.json) · [Original runs](../codex-030-benchmark-execution/README.md)

**先过拟合门槛，再解释目标泛化。** 两个更新在被教过的目标上也都没有完成任务，不能把另一侧的零分解释为未见目标特有的失败。更新前同一批起点上，分别有 6 次和 10 次完成，但没有一个物理起点能靠换指令把两个目标都做对。分开看两列成功率会漏掉这一点。

## What the training records establish

For each of two SmolVLA updates (one seed, 1,200 steps) the [sampler audit](../codex-146-supervision-exposure/coverage146.py) accounts for 19,200 positions. Only alphabet soup, BBQ sauce and butter were action targets, 6,400 positions each. Both updates **failed the original fit gate**. One uses original layouts, the other includes swaps. Training says “pick up the …”; Core says “Pick the …”. The action template matches, not the literal strings.

Each evaluation start has two placements of the objects and two requests per placement. A request on either side has the same state digest, seed, physical budget and basket goal template as its partner. Twenty starts give 40 mixed pairs. Only ten pairs have their supervised target on the original A side. Five other starts give ten pairs in which **neither** target was supervised. These pairs retain A/B order. All four held-stage targets were placed as bystanders in at least one training scene definition. That is not evidence of camera visibility, pretraining novelty or a learned action. The [rotation protocol](../codex-152-target-rotation/PROTOCOL.md) is a different, stronger exposure control.

## Results on the same 40 mixed pairs

Left and right are defined by the **update's** supervision, not by the reference model's history. Each cell counts successes out of 40. “Both” requires two separate runs at the same state with opposite requests. First means a stable, unambiguous requested first grasp, including failures and missing grasps in the denominator. Terminal success uses the original strict rule.

| Checkpoint | Strict left | Strict right | Strict both | First left | First right | First both |
|---|---:|---:|---:|---:|---:|---:|
| Before either update | 6 | 10 | 0 | 15 | 12 | 3 |
| A0D0 | 0 | 0 | 0 | 0 | 2 | 0 |
| A0D1 | 0 | 0 | 0 | 0 | 5 | 0 |

The reference loses all 16 strict successes under either update. Even the two and five correct first grasps on the right are **new requests**, not retained hits. When zero left requests succeed, right success given left success is **undefined**, not zero. No start passed all four strict requests. On the separate ten milk / cream cheese controls the reference passes 4 / 1 with zero shared, and each update passes 0 / 0. The reference is counted once, not twice. In the mixed panel BBQ sauce accounts for 30 left requests; on the right the reference passes 1/20 pudding, 4/10 cream cheese and 5/10 ketchup. Object, location, source and supervision are not randomized. Do not infer an OOD gap, architecture defect or even a benefit of seeing fewer targets.

## Reproduce the archive

From repository root, Python 3.10+ and NumPy, no model, GPU or simulator:

```sh
D=experiments/shared/codex-346-core-stage-targets
python -I -B "$D/audit346.py"
python -I -B "$D/score346.py"
python -I -B -S "$D/recount346.py"
python -I -B -m unittest discover -s "$D"
```

The first reader reconstructs the sampling, fit, placement, adapter and handover checks without decoding the outcome rows of 09b. The second verifies the three complete public projections (560 rows each) and their pairwise changes. The third independently reconstructs every result matrix from compact columns and explicit object pairs. None authenticates private training execution, observes camera images or repeats physical replay. This is a post-hoc analysis, not a new participant.

## Use with a new Core self-check

1. The trusted organizer audits the full sampled training stage, including its fit check. Use only the canonical Object sources 0–6 and the single basket manipulation template. If coverage is incomplete, scopes are mixed, or weights cannot be bound, do not supply an invented negative. Keep proof of condition isolation and store the input hash independently of participants.
2. Build a JSON object with exactly `training` (see [an example](A0D0.json), not the whole example file), `adapter` (the six fields from `run.json` → `adapter.interface` with `revision` the weights SHA-256), `geometry` (100 Object quartet episode IDs mapped to the evaluator's handover state hashes), and `train_starts` (one handover state hash per combined training sample in its original order). Use the same state encoding for both. Hash the canonical JSON with `vla_diag_supervision.digest`; do not use a participant's own checksum as verification. The organizer must authenticate the stream, not just its totals.
3. Enroll before decoding scores. Retain the printed `evidence` pin separately. Then score a completed four-file Core run. The optional before-update reference must differ only in weights at the adapter boundary and match every paired start.

```sh
python -B -I scripts/vla_diag_core_exposure.py inputs.json --pin "$INPUT_SHA" --out pairs.json
python -B -I scripts/vla_diag_core_transfer.py pairs.json --pin "$PAIR_SHA" --run "$AFTER" --reference "$BEFORE"
```

`pairs` compares left with right; `first_then_strict` compares first choice with terminal completion; `to_update` compares the same request before and after. `left_only` and `right_only` always follow the indicated order. Only `held_out_as_stage_target` is a mixed comparison. `neither_supervised` and `both_supervised` are controls, never silently pooled. The tool does not certify the fit of a new update. Report its independently audited fit status alongside the counts or leave interpretation unresolved.
