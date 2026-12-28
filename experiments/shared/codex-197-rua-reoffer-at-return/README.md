# After a learned skill returns: hold or try again?

[Protocol and interruption log](../2026-12-28-codex-197-rua-reoffer-at-return.md) · [Frozen plan](plan.json) · [Complete-pair audit](screened.json) · [Command host](../../../scripts/vla_diag_rua_reoffer.py) · [Portable scorer](../../../scripts/vla_diag_rua_retry_value.py)

**Retrying saved five placements and spoiled three.** This is a paired comparison of measured alternatives at the same state, not a comparison of two agents. Of 46 eligible returns, only eight had a different strict verdict under the two actions.

## How to read the denominator

* The [return panel](../codex-192-rua-learned-return-check/README.md) deliberately paired one clear success and one clear failure of different skills on the same request. Its 24 requests have 23 distinct starts and 48 returned states. The sample is not a success-prevalence estimate.
* **Full score withheld.** Of 96 registered branches, 94 were new and two were identical to existing holds. All 94 new branches have independent CPU motion and state replays. One hold (slot 84) failed the end-of-run device check. The [original record](interrupted4.json.gz) remains unchanged, with no reissue. We withheld all four branches of request 21, including three otherwise valid records. The complete-pair sensitivity analysis below uses **23 requests, 22 starts, 46 returned states and 92 branches**. The 16-pair origin-balanced analysis is a subset, not additional trials. Device checks were at the boundaries.
* The original prefixes are 280 actual applied commands from TBD-VLA or MolmoAct2. Replaying each in its original world must reproduce the command and state streams, last state, and two supervisor image digests. The controller does not see the initial verdict, source or alternative outcome. No world reset or extra time at the cut. One state has two measured alternatives, not two independent starts.
* **HOLD** sends six zero increments and preserves the last gripper command for 280 more ticks. **RETRY** starts a fresh MolmoAct2 skill on the original single instruction and current native observations, issuing 28 ten-tick blocks. Both consume 14 more simulated seconds. The host enforces one 560-tick cap at 20 Hz in lockstep and a 180 s guard. Strict requires the requested predicate and no monitored finger contact for the last ten ticks. Adding direct receiver support gave identical paired verdicts here, not by definition.

| State at return | Both succeed | Only hold | Only retry | Neither | Hold total | Retry total |
|---|---:|---:|---:|---:|---:|---:|
| Initially successful (23) | 19 | 3 | 0 | 1 | 22 | 19 |
| Initially failed (23) | 0 | 0 | 5 | 18 | 0 | 5 |
| Complete pairs (46) | 19 | 3 | 5 | 19 | 22 | 24 |
| Origin-balanced subset (32) | 14 | 1 | 5 | 12 | 15 | 19 |

The best possible choice **between these two measured actions** is 27/46. The 19 ties at failure are not missed rescues; one was initially a success that failed even under hold. All five gains followed a TBD-VLA return and all three costs followed a MolmoAct2 return. The retry controller was always MolmoAct2. A fresh draw, changed skill identity and a changed physical state must not be conflated with a pure benefit of retrying the same controller.

For the two identical holds, we bound the original single-skill parent, reset and prefix to [196](../codex-196-rua-passive-retention-control/README.md) slots 15 and 19 and rescored the requested atom plus all monitored contacts. We did not borrow the earlier two-goal verdict. They are included once and excluded from new timing sums. Among the 90 new records in this analysis, 44 holds took 437.558 wall seconds and 46 retries took 1,346.125, **including** 887.667 s waiting on 1,288 real calls. The clocks include prefix execution, not original prefix inference, the upper model or a continuously advancing deployment. They are not estimates of user-visible latency.

## Recount or score another worker

From the repository root, Python 3.10+, NumPy and Pillow for the public recount. Use an unused export folder. The portable scorer itself uses only the standard library. These commands check the evidence; they do not regenerate private action arrays or render camera frames.

```sh
D=experiments/shared/codex-197-rua-reoffer-at-return
python "$D/screened197.py" --export checked-forks
python -m unittest discover -s "$D"
M=scripts/vla_diag_rua_retry_value.py
python -I -S "$M" score checked-forks --pin 4edeaeb67ee36bed048ce9b88d0de7c37d102f5872fe5a32444974f107901e17 --choices checked-forks/accept_first.json
```

`accept_first.json` and `reject_first.json` are **rule projections** of the earlier verifier, mapping acceptance to HOLD and rejection to RETRY. Both reach 24 strict successes in the 46-state analysis, using 36 or 40 retries. This is not an explicit action decision.

For your own panel, run `python scripts/vla_diag_rua_retry_value.py demo toy-forks`. In a new directory prepare `plan.json` following the example. `parent` is the original motion receipt, `prefix` binds the first 280 commands, state sequence and last state, `skill` identifies the fixed retry policy and `hold` / `retry` are distinct precommitted tickets. Run `freeze DIR` and retain the digest independently before execution. Log both branches in `branches.json` from an independent evaluator: ten terminal digits (1 for predicate plus 2 for direct support), `contact` for any monitored finger contact in that window, true physical receipt, same parent and prefix, branch, clock and call count. Supply optional `--choices` as a JSON map from parent receipt to `hold` or `retry`. No missing, reused, invalid or unconfirmed actions. The utility checks structure, not simulation authenticity. A fixed-count uniform expectation is an exact mean over choice allocations, not a statistical significance test.
