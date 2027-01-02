# What changes when the instruction changes at the same start?

[中文实验记录与全表](../2027-01-02-codex-486-core-request-transfer.md) · [Scorer](../../../scripts/vla_diag_request_transfer.py) · [Task counts and intervals](report.json) · [Independent audit](audit486.py)

**换指令后成功率相同，能否复用原来做对的场景却不同。** GR00T 和 UniVLA 的新指令都是 24/80；在同一个起点原、新两次都成功的分别是 22/80 和 14/80。另一个例子：TBD-VLA 和 MolmoAct2 都有 37/80 对双过，但前者在 11 个任务双过至少一次，后者只有 9 个；要求 5 个起点都双过，则分别是 4 个和 5 个。不是让一个机器人同时做两个任务，也不能证明模型理解或不理解语言。

## Use a completed local evaluation

From the checkout root with Python 3.10+ and NumPy, point the reader at the untouched output of a [full Core self-check](../../../docs/vla_diag_quickstart.md):

```sh
python -B -I scripts/vla_diag_request_transfer.py --out "$MY_COMPLETED_CORE_DIR" --text
```

Omit `--text` for JSON. The reader verifies the card, applicability, episode and CPU replay receipts, event consistency and handover equality. Smoke tests and incomplete runs do not qualify. A policy without language input keeps its original count on the matched subset; the other results are `NC`, not failures. No simulation, model, network or new trials. The checks validate the supplied evidence, not policy identity.

## Reproduce the examples

```sh
python -B -I experiments/shared/codex-486-core-request-transfer/recount486.py
python -B -I experiments/shared/codex-486-core-request-transfer/recount486.py --detail tbdvla
python -B -I -S experiments/shared/codex-486-core-request-transfer/audit486.py
python -B -I -m unittest discover -s experiments/shared/codex-486-core-request-transfer
```

`--detail external_03` shows one separate adapter example, not another native policy. Its public projection has no action or terminal digests and no timing, so these comparisons are **null**. `recount486.py` checks the frozen ledger and release, paired matrix, original event projection, and [additional paired fields](paired.json) before comparing the recomputed report. [The extraction code](evidence486.py) documents how an organizer with the original shards can verify their earlier commitments. The independent standard-library reader works from the public arrays, without importing the scorer. This reproduces the arithmetic, not the private extraction, CPU physics replay or inference.

## Read the numbers

A is `s0`, B is `C2_rebind`. Both the instruction and the required result change. There are **16 tasks × 5 starts**, not all 100 clean trials: change the referent of a bowl description (25), change the grocery item (25), change only the destination (15), change item and destination (5), change the mug then close the door (5), or exchange the two mug assignments (5). Each pair shares task, start, seed, budget and a physical handover digest.

| Native example | A | B | Both | A only | B only | Neither | Tasks with ≥1 / 5 joint successes |
|---|---:|---:|---:|---:|---:|---:|---:|
| GR00T | 53 | 24 | 22 | 31 | 2 | 25 | 7 / 3 |
| UniVLA | 52 | 24 | 14 | 38 | 10 | 18 | 6 / 0 |
| TBD-VLA | 63 | 45 | 37 | 26 | 8 | 9 | 11 / 4 |
| MolmoAct2 | 69 | 43 | 37 | 32 | 6 | 5 | 9 / 5 |

- **Two runs vs two goals.** `strict` compares terminal success on the two executions. `goals_on_b` checks only the B execution against two requirements. In the TBD-VLA example, 7 B executions meet only the old requirement. Just 4 of these are among the 26 A-only pairs. We cannot reverse this test on A; no symmetric exclusivity claim follows. A different action digest alone is not evidence of grounding.
- **Where success was lost.** For the same 26 pairs, the B run did not touch the target in 12, touched without a stable grasp in 1, grasped without reaching the goal in 4, and achieved strict success before losing it in 9. Those 9 even held for 20 further steps after first success. `endpoint_contact` means a held terminal goal with finger contact. These flags can overlap. They are not extra failures. `ever` needs a ten-step strict streak, not one frame. `strict20` has denominator `followed`, not all successes.
- **First selection.** Only the 50 single-object changes with a fixed receiver count here. The table keeps no stable grasp separate from an unrelated or simultaneous grasp. TBD-VLA's first stable grasp matched both requests in 36/50; only 24/50 also finished both strictly. A destination change can require grasping the same object twice and is excluded from this analysis.
- **Contact and time.** `relaxed` permits receiver-only finger contact over the last ten steps; it is not a harmlessness test. `other_run3` flags three consecutive steps involving monitored objects outside the target and receiver sets. Neither this flag nor its absence measures damage. `infer_us` sums worker-reported replanning durations, rounded per call to microsecond resolution. It is not wall time, queueing delay or a live Pace score.
- **Uncertainty.** `ci95_counts` are exact empirical bootstrap percentile endpoints in counts (divide by 80 for rates). Resample source tasks with replacement inside each family, keeping their five paired starts together. `delta` means B minus A. This describes the registered tasks; the small strata are descriptive. No paraphrase, training exposure, architecture or causal claim.
