# Real-weight external worker on Tree-40

[Protocol](../2026-12-27-codex-137-rua-tree-real-worker.md) · [Answers](answers.json) · [Receipts](receipts.json) · [Card](card.json)

The 2B planner reads only the [Tree-40 interface](../codex-136-rua-interactive-tree/README.md).
Each choice selects the next previously measured physical state. This is **new
inference on verified branches**, not 40 new online trajectories. The 8B
comparison is a reconstruction of [131](../codex-131-rua-living-hybrid/README.md),
not a rerun. Both resolve the same conditions and skill menu. The agent does
not see the evaluator's fault, ground truth or labels.

| Transfer, four layouts | Correct pickup | Both choices correct | Normal strict | Blocked strict | Appropriate on both / eligible | False DONE / DONE | Missed / strict |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2B worker | 32/32 | 24/32 | 12/16 | 0/16 | 0/12 | 20/32 | 0/12 |
| 8B archived | 20/32 | 20/32 | 10/16 | 5/16 | 5/10 | 1/5 | 11/15 |

The 2B worker opened again on four normal releases, never after the actual
block, and always claimed DONE. The 8B agent missed 11 of 15 successes. Of
32 requested conditions, both achieved strict in eight, 2B alone in four,
8B alone in seven and neither in 13. Comparing **choices** instead requires
identical stimuli. Across the four decision stages only 8, 10, 16 and 10
distinct transfer inputs match, respectively; downstream paths can diverge.
These data do not establish an effect of size, architecture or training.

The 2B sessions use the [pinned worker](infer137.py), CPU bfloat16, greedy
SDPA and eight threads. The eight development conditions used 22 distinct
inputs; the 32 transfer conditions used 88. There were 160 references in all.
Timings reflect local compute and transport of distinct messages, including
first-call startup in host waits, not a complete online control budget.

## Verify without images or a checkpoint

```sh
D=experiments/shared/codex-137-rua-tree-real-worker
python "$D/card137.py"
python -m unittest discover -s "$D"
python scripts/vla_diag_rua_tree.py score "$D/answers.json" fresh-card.json
```

The last command should produce the `selected` subcard. The first also checks
worker code hashes, synthetic stability, snapshot profile, token caps, prompt,
request and response binding, session boundaries and match to the earlier 8B
conditions. During collection `exam137.py` additionally verified every private
RGB input and exact packet against the host record. A published digest alone
cannot certify another submission's checkpoint.

For independent use, the worker argv is `python -u infer137.py CHECKPOINT OUT`
with paths adjusted to the isolated worker environment. It requires the
pinned snapshot and files in the [model contract](../vla-diag-multimodel-and-pace/expansion_contract.py),
`CUDA_VISIBLE_DEVICES=''`, `HF_HUB_OFFLINE=1`, eight CPU threads and the
versions in `profile()`. `OUT` must be new, separate from the evaluator, and
receives only checks and bounded response records. For a split reproduction
run `exam137.py` with trusted JSON argv on `dev`, collect `gate.json` and
`calls.jsonl` into its dev ledger and `--seal` that split. Verify it and use
its digest as `--pilot` before doing the same on `transfer`. Do not reuse an
output directory, resume an unknown call or feed prior answers to a worker.
