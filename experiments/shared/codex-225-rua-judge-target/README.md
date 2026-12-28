# A returned skill is not the user's target

[Registration](../2026-12-28-codex-225-rua-judge-target.md) · [User request roster](plan.json) · [Development](development.json) · [Transfer](transfer.json) · [Portable audit](../../../scripts/vla_diag_rua_judge_target.py)

The living-room agent reported `DONE` on a request for **chocolate pudding on the plate**. The robot placed cream cheese there instead. The wrong object met the predicate and support check for all ten final ticks. The requested one never met it in that window. This is transfer index 8 in the [original live panel](../codex-131-rua-living-hybrid/README.md), with no goal change or release fault. Checking the agent's selected target would have hidden the only false `DONE` in that panel. This does not establish why the agent made the claim.

## Recount the same physical execution against three different targets

Use the user's **last effective request** for judging. The initial request and the selected skill are deliberate wrong-judge controls. For all three we ask whether both the native predicate and direct receiver contact persisted for ten terminal ticks. Neither an agent's report nor this diagnostic can replace the independent strict check, which includes release. Strict and supported final goals happened to agree on these records, not by definition.

| Existing online transfer panel | Current goal supported | Selected goal only | Current only vs selected | Initial only | Current only vs initial | False DONE / DONE | FAILED / strict |
|---|---:|---:|---:|---:|---:|---:|---:|
| [Living room](../codex-131-rua-living-hybrid/README.md) | 15/32 | 7 | 0 | 0 | 9 | 1/5 | 11/15 |
| [Kitchen and study](../codex-176-rua-tray-hybrid/README.md) | 45/64 | 4 | 0 | 0 | 27 | 0/10 | 35/45 |

* Scoring the selected goal instead would count 22 rather than 15 supported placements in the first panel and 49 rather than 45 in the second. Not every wrong selection was successfully executed: the agent selected a different route 12 and 8 times, respectively.
* Keeping the initial goal would miss 9/16 and 27/32 **changed requests**. Unchanged requests have no such disagreements by construction. These are sensitivity counts from the same recordings, not errors in the published parent scores.
* Panels contain four transfer layouts per graph, crossed instructions and release conditions. They are separate analyses of an existing bounded 8B agent, not independent new tasks, a comparison of runtimes, or new policy calls. No `DONE` accuracy can be inferred when the denominator is empty. All reports here are lockstep, not live deadline results.

## Reproduce

From the repository root, Python 3.10+, NumPy and Pillow. The second command uses only the standard library and reads both original archives rather than normalized records. No inference or simulator required.

```sh
D=experiments/shared/codex-225-rua-judge-target
python "$D/ledger225.py" transfer --out new-judge-example
python -I -S "$D/independent225.py" transfer
python -m unittest discover -s "$D"
python scripts/vla_diag_rua_audit.py --fairness
```

## Check your own completed episodes

Use the exported files above as a schema example. For your own panel, commit the plan **before** collecting decisions. Keep each run, split and sensor profile separate. Require one complete physically verified recording per trial, with evaluator-owned ground truth. Never send the plan or outcome fields to the worker. Retain truncated motions in the [live budget report](../codex-150-rua-live-budget/README.md); this audit intentionally rejects incomplete motion records rather than marking them as failures or dropping them.

```sh
CHECK=scripts/vla_diag_rua_judge_target.py
BASE=new-judge-example/225-living-transfer
PIN=$(python -I -S "$CHECK" "$BASE-plan.json")
# For a new run, save PIN independently, then collect the episodes before scoring.
python -I -S "$CHECK" "$BASE-plan.json" --pin "$PIN" --records "$BASE-records.json"
```

1. Plan: unique ID, surface, initial and final requested atom and interruption flag per scheduled trial. Use a common horizon and one vocabulary of atomic placements. In this example `a/b` select pudding/cream cheese and `p/r` denote plate/other receiver. The latter is a basket or tray according to the panel. `ticket = bind(PIN, trial)` commits to user intent and order through the plan digest.
2. Records in roster order: echo `ticket`, the selected atom (null if unavailable), status and declaration. Only `accepted` permits `DONE` or `FAILED`; `late`, `invalid` and `missing` require a null answer. There is no fallback from the selected atom to the user goal.
3. Physical record: repeat the ticket and **final requested goal**, number of ticks, executed command and state SHA-256 digests, independent strict boolean, and the last ten observations for every atom. Each digit is `predicate + 2 * direct_contact` (0–3). The trusted host must independently replay and compare the physical evidence first. Set `replay` to the canonical digest of that verified projection. The example builder additionally verifies the original full replay receipt and parent card. The portable checker detects mismatched records, not fabricated evidence from an untrusted judge.
4. `proxy_only` and `final_only` use only trials with that proxy defined. Check `unavailable` separately. A missed declaration is an explicit `FAILED` on a verified success. Missing or late replies have their own counts. Do not sum the errors of the two hypothetical judges.
