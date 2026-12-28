# Are two supervisors responding to the same hand-back differently?

[Registration](../2026-12-29-codex-243-rua-matched-supervisors.md) · [Paired evaluator](../../../scripts/vla_diag_rua_matched_choices.py) · [Independent counter](recount243.py)

A valid action need not be robust to how the menu was displayed. Recheck each of the six orders at the **same** return. Changing a decision is not necessarily helpful, and a consistent decision can be wrong.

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
