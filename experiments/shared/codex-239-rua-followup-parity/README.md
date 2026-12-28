# Who had time for a follow-up?

[Registration](../2026-12-29-codex-239-rua-followup-parity.md) · [Portable Python checker](../../../scripts/vla_diag_rua_followup.py) · [Source bindings](panels239.py)

A robot can place the object correctly but leave only three ticks to observe it. **No complete follow-up is not a failed follow-up.** Always keep the number of shared opportunities beside the conditional comparison. Do not rank two controllers by comparing success rates measured on different subsets.

## Use your own paired trials

Python 3.10+ standard library only. Before deployment save `plan.json`, run `freeze` and keep its pin separately. For an existing archive, disclose that the binding is retrospective. These checks cannot authenticate an evaluator or prove that two tasks were matched.

```sh
A=scripts/vla_diag_rua_followup.py
PIN=$(python -B -I -S "$A" freeze plan.json)
python -B -I -S "$A" score plan.json receipts.json --pin "$PIN"
```

* The plan has exactly `schema` (`rua-paired-followup-v1`), `ticks`, `hz` (positive integers, at least ten ticks), `judge`, `left`, `right` (digests of the shared judge and two execution profiles) and `pairs`. Each pair has exactly `start`, `request`, `left`, `right`: the digests of the shared physical start, the instruction including intervention and the two unique tickets. Multiple requests can share one start. Fix resets, control conventions, inputs and permissions, camera caching, clock and wall limits separately; a paired table is not a fairness certificate.
* The evaluator, not the policy, supplies a JSON list of `ticket`, `replay`, `terminal`, `binding` records. Use the replay digest verified by your physical validator. The binding is `digest([PIN, ticket, replay, terminal])`, where `digest(x)` is the lowercase SHA-256 hex of `json.dumps(x,allow_nan=False,sort_keys=True,separators=(',',':')).encode()`. Do not substitute zeros, a model's declaration, or a partial trial. A repeated replay digest is possible for physically identical commands; a repeated ticket is not.
* `terminal` is exactly `horizon`, `strict`, `strict_first`, `followed`, `strict20`, `any_later_strict_loss`, `endpoint_strict_loss`. A strict tick satisfies the requested predicate without monitored finger contact. `strict` requires the last ten such ticks in succession. `strict_first` is the **one-based last tick** of the first ten-tick run. When it is null, `strict` and `followed` are false and the remaining three flags are null. Otherwise the two loss flags mean any subsequent non-strict tick and a non-strict endpoint respectively. `followed` requires at least 20 further ticks. `strict20` tests all twenty, or must be null if unfollowed.

`spare_ticks` is horizon minus 20 minus first completion. Negative means late. Time differences are right minus left **in simulated ticks**, conditional on reaching in both arms. The 4×4 table distinguishes never reaching, arriving late, observed loss and observed retention. The conditional comparison is null without common opportunities. A late arrival remains late even when a loss is visible. Among all who ever reached, such a loss rules out twenty uninterrupted ticks. Only late arrivals without observed loss contribute uncertainty to `hold_bounds_given_reached`. These are logical limits on missing outcomes, not a confidence interval, a new score or a simulation beyond the horizon.
