# Are two supervisors responding to the same hand-back differently?

[Registration](../2026-12-29-codex-243-rua-matched-supervisors.md) · [Paired evaluator](../../../scripts/vla_diag_rua_matched_choices.py) · [Independent counter](recount243.py)

A valid action need not be robust to how the menu was displayed. Recheck each of the six orders at the **same** return. Changing a decision is not necessarily helpful, and a consistent decision can be wrong.

## Which supervisor requests more retries?

**The answer reverses when the actions are reordered.** The same 126 hand-backs (63 starts, two first controllers) went to Qwen3-VL-2B-Instruct and Qwen3-VL-8B-Instruct. Each saw the same two views and request, with no outcome label. HOLD commands zero arm increments while keeping the gripper sign as physics advances; SAME or SWITCH requests another attempt with the original or the other controller. The rows below count **decisions**, not executed retries. They are alternative presentations of the same returns, not independent trials.

| Display order | 2B retries | 8B retries | 8B adds / removes a retry vs 2B | Both request a retry but choose different controllers |
|---|---:|---:|---:|---:|
| HOLD, SAME, SWITCH | 0 | 79 | 79 / 0 | 0 |
| SAME, SWITCH, HOLD | 0 | 72 | 72 / 0 | 0 |
| SWITCH, HOLD, SAME | 126 | 89 | 0 / 37 | 18 |
| HOLD, SWITCH, SAME | 10 | 71 | 68 / 7 | 3 |
| SAME, HOLD, SWITCH | 43 | 69 | 44 / 18 | 5 |
| SWITCH, SAME, HOLD | 126 | 82 | 0 / 44 | 12 |
| Six votes, HOLD unless one action wins at least four | 0 | 71 | 71 / 0 | 0 |

Every reply parsed. Across all six orders the same **action** persisted on 0/126 (2B) and 94/126 (8B); neither worker consistently selected the same list **position** on any return. Even holding SAME first, exchanging the last two options changed 43 and 9 choices respectively. Both changed at three of the same returns.

Do not count the 48 (2B) and 4 (8B) fallbacks as deliberate HOLD majorities. On the 74 returns where **both** had an outright majority, 2B always chose HOLD; 8B chose HOLD 31, SAME 4 and SWITCH 39 times. Excluding all six historically overlapping starts leaves 114 returns: the fixed-action counts are 0 and 85, and requests under the six-vote rule are 0 and 68. This is a sensitivity check, not another sample.

Each worker has 906 distinct packets including gray controls (780 new, 126 reused). The two workers ran in different environments. No inference-speed, model-size, physical-success or online deployment claim follows. Five of 68 scheduled starts remain excluded by the upstream device audit; no full-panel score is assigned.

## Reproduce the comparison

From the repository root, [rebuild the report](comparison.json) and verify the [portable example](portable.md) without a model. Choose a **new** ZIP filename:

```sh
D=experiments/shared/codex-243-rua-matched-supervisors
python -B -I -S "$D/recount243.py"
python -B -I -S "$D/bundle243.py" --out RUA-Matched-243.zip
```

Archive SHA-256: `b2dbe88c1364295e1250f5735c23fa7d6b60b3c16c6c86ba376a43fdbfc38ed9`. In a fresh extraction, run `python -B -I -S verify243.py`. Both counters must return decision digest `6eb9884dc9a600f0a0771c7efa8e028f78048a94efd2ec4ec34357000a66d091`.

## Compare your own supervisors

1. Run the [six-order protocol](../codex-237-rua-unselected-delegation/README.md#a-standalone-example) on a frozen sample, with one independent worker and a fresh output directory **per supervisor**. Retain the evaluator's original pin. Compare answers to the same final menu line across workers. Do not reveal source identities, task outcomes, or one worker's answers to the other.
2. From the repository root, using Python 3.10+ with no packages, substitute your input paths. The command below is read-only. It rebuilds the prompts and image packets, checks both receipts against each packet and matches by key even if file order differs. It does not make any new calls.

```sh
python -B -I -S scripts/vla_diag_rua_matched_choices.py sample --pin "$PIN" \
  --left worker_a/session/answers.json --right worker_b/session/answers.json
```

3. Read `matrix` from **row = left** to **column = right**. `added_retry` is HOLD → SAME/SWITCH. `removed_retry` is the reverse. `changed_controller` is SAME ↔ SWITCH. They count decisions, not skill calls, saved time or physical recoveries. A rule requiring six decisions cannot be charged as one. `recorded_wait_ns` includes all distinct packets in each input file, including reused ones. Count new charges separately with your own call log.

| Report field | What is paired per physical hand-back? |
|---|---|
| `fixed_action` / `fixed_position` | Same action / same list position in all six orders. These are different controls. |
| `swapped_tail[W]` | Did the decision change when W remained first and the other two options swapped? |
| `menus[...].vs_gray` | Did the decision differ with both camera inputs replaced by gray? This tests sensitivity, not correctness. A shared control packet is billed once but compared to each eligible return. |
| `fallback` | No action got four out of six valid votes. This maps to HOLD under `majority_else_hold`, not to an explicit HOLD majority. |
| `both_majorities` | Decisions only where **both** workers had four or more votes for a single action. |

`both`, `left_only`, `right_only`, `neither` count jointly resolved cases. An invalid word makes that comparison unresolved, not a HOLD or a negative. A missing, repeated or mismatched packet blocks the comparison. Back the records with an independent evaluator: hashes alone cannot prove worker identity or that the images came from the simulator. The tool does not read retry outcomes or provide a physical score.
