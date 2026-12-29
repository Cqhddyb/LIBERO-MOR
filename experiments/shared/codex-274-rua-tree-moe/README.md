# Compare supervisors on the same physical branches

[Registration](../2026-12-29-codex-274-rua-tree-moe.md) · [Reusable reader](../../../scripts/vla_diag_rua_tree_panel.py) · [Tree-40 protocol and worker](../codex-136-rua-interactive-tree/README.md)

## Compare your own decision files

Use Python 3.10+ with NumPy and Pillow. No inference, simulator, weights or RGB
archive is needed for rescoring. Generate new answers with the linked `run`
command from Tree-40. Then give each file a distinct label, in the desired
order for the directed disagreement tables. Use a fresh output file.

```sh
D=experiments/shared/codex-274-rua-tree-moe
python "$D/base274.py"
python -m unittest discover -s "$D"
python scripts/vla_diag_rua_tree_panel.py comparison.json \
  --peer archived_2B experiments/shared/codex-137-rua-tree-real-worker/answers.json \
  --peer candidate result/answers.json
```

The reader authenticates the source roster and recomputes all reachable
inputs and physical outcomes. It cannot authenticate a submitted checkpoint.
A reserved label or file name is not evidence of a model run. Compare the
8 development and 32 transfer requests separately. There are four transfer
layouts of **one scene graph**, not 32 tasks or new online rollouts.

* `selected` uses each supervisor's decisions and the user's final intent.
  An invalid motion stops the path with an unknown physical result. An invalid
  final declaration does not erase that result. `first_observed_discrepancy`
  describes the first mismatch, not its underlying cause.
* `normal_and_blocked` needs strict success both normally and after the
  attempted release is interrupted. `all_four` also requires both the original
  and changed destination at that start. `appropriate_both` instead checks
  selective takeover on eligible pairs. A redundant opening can succeed.
* `same_upstream_tails` keeps the chosen pickup, placement, physical prefix and
  fault fixed. At tick 240, either delegate withdrawal for 40 ticks, or directly
  open for 20 and delegate withdrawal for 20. These are measured alternatives,
  **not** full Direct vs Hybrid, new policy episodes, or a choice made by the
  model. `either_tail_upper_bound` uses hindsight. Missing earlier decisions do
  not produce a tail. `actual_per_opportunity` includes invalid recovery in
  its denominator; `selected_to_*` uses only physically observed pairs.
* `comparisons` counts strict gains and losses by matched user request. It
  counts decision agreement only once per identical text and two-image input.
  Distinct inputs, references and original model calls can differ. Do not add
  host waits and local inference time, or infer online speed from these files.

## Archived controls, no new inference

The [8B episode records](../codex-131-rua-living-hybrid/README.md) and
[2B replay decisions](../codex-137-rua-tree-real-worker/README.md) reproduce
the following transfer results. These are the original conditions, not a new
sample. The fixed-tail columns share each row's own upstream choices.

| Supervisor | Strict | Both releases | Selective on eligible pairs | Always delegate | Always reopen | Either tail |
|---|---:|---:|---:|---:|---:|---:|
| 8B | 15/32 | 5/16 | 5/10 | 10/32 | 20/32 | 20/32 |
| 2B | 12/32 | 0/16 | 0/12 | 12/32 | 24/32 | 24/32 |

There are 88 distinct inputs per row but 128 actual 8B calls versus 88 for
2B. Only 8 pickup, 10 placement, 16 hand-back and 10 declaration inputs are
identical across supervisors. The higher 2B tail ceiling does not establish
that it can choose the right tail. Neither row identifies a training or
architecture effect.
