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

## Fixed-command check: did a change of writer hide a delay?

[40 matched controls](codec.json) use the [same 238 records](../codex-238-rua-takeover-gripper-contract/README.md), not additional trials. The native writer is left. On the right a known missing inverse changes only the direct gripper channel. The last first-hit tick allowing a full check is 260 of 280. On the 16 blocked transfer requests the native path had **4–5 ticks to spare**. The altered path was **17 ticks short** on 15 and **19 short** on one. Thus 15 had three subsequent observations and one had only one. All still ended strict. The numbers cannot distinguish holding from failing in the unobserved future; the logical range is 0–16 of 16. The normal transfer controls had 24–25 ticks to spare under either writer. Keep the separate development groups out of transfer counts.

To verify the source and export a portable example (from a checkout with the benchmark dependencies):

```sh
D=experiments/shared/codex-239-rua-followup-parity
python -B "$D/panels239.py" codec --export fresh-codec
```

## Two learned policies on the same 272 requests

[Panel B](learned.json) uses all four one-object requests at each of 68 shared physical starts from the [TBD-VLA](../codex-177-atlas-workspace-complement/README.md) and [MolmoAct2](../codex-182-atlas-molmo-workspaces/README.md) panels. The 32 additional MolmoAct2-only requests are not paired. There is no outcome selection. These are original policy measurements, not online supervisor trials.

| Event | TBD-VLA (left) | MolmoAct2 (right) |
|---|---:|---:|
| Reached strict at least once | 32/272 | 66/272 |
| Complete follow-up available among those reaching | 31/32 | 65/66 |
| Held for the next 20 ticks when observed | 29/31 | 65/65 |
| Logical bounds on uninterrupted retention among those reaching | 29–30 of 32 | 65–66 of 66 |
| Passed follow-up but failed the terminal check | 9/29 | 4/65 |
| Strict at the end of the episode | 23/272 | 62/272 |

**On just 16 requests were both follow-ups observable.** All 16 passed on both sides, but both still passed at the end on only nine. Four ended strict only for MolmoAct2 and three only for TBD-VLA. The two living and study workspaces had no common follow-up, not a zero retention rate. Over all 272 requests ten ended strict for both, including one without a full left follow-up. Restricting a comparison to common follow-ups selects states where both controllers had already succeeded early enough. It cannot establish equal reliability on the full task set.

Verify with `python -B "$D/panels239.py" learned --export fresh-learned`. Source exports require the checkout's measurement dependencies. Scoring the exported files needs only the portable checker above.

## Standalone examples

Run `python -B "$D/bundle239.py" followup.zip` from the checkout using the source dependencies. Unzip in a new directory and run `python -B -I -S verify239.py` there. [Inside the package](portable.md) there are five independent input folders (one per protocol stratum plus the shared policy panel), a pinned reference output per folder, checksums, the CLI and an independent count of shared opportunities and endpoints. No private paths, images or commands are required. The published ZIP SHA-256 is `444f49dc9853b05fac6aa60a60831f33d93d7ecf99a391783d5494f2836d174e`. Rebuilding with a modified scorer or instructions should change that digest.

For new trials, add `--after-pass` to `score` for [terminal outcomes given both passed](endpoint_after_pass.json). It yields `null` when neither a common opportunity nor a joint pass is available, and also when there were opportunities but zero joint passes. Distinguish those cases with `common_followed` and `paired_strict20`. Without the flag the original report is unchanged. Both modes reject conflicting terminal fields for a shared replay digest **within a request**, even if both bindings have been recomputed. Distinct trials need distinct tickets; two independent executions may give the same result.
