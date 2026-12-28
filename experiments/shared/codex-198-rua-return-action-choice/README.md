# When should a supervisor ask the learned skill to try again?

[Registration](../2026-12-28-codex-198-rua-return-action-choice.md) · [Visible action question](../../../scripts/vla_diag_rua_return_action.py) · [Decisions](actions.json) · [Physical comparison](comparison.json) · [Measured alternatives and exclusions](../codex-197-rua-reoffer-at-return/README.md)

**The same 24 strict successes cost 29 or 39 retries, depending on which action was listed first.** That is a difference of ten delegated skills, or 280 ten-action policy queries. It is not 280 extra physics ticks. Each of the two actions always used the same 280 remaining ticks.

## Separate decisions from their consequences

Qwen3-VL-8B-Instruct saw the current front and wrist views and the instruction, not the previous worker, its performance, the other return or either continuation. It chose between sending zero arm increments while preserving the last gripper command (**HOLD**) and delegating the original instruction to a fresh MolmoAct2 skill (**RETRY**). We reversed only the final menu line, not the definitions. Both orders used the same image bytes. The answers were given in a separate stateless process; the score joins them to both independently measured alternatives, not to a new online episode.

| Decision evidence on all **48** states | HOLD listed first | RETRY listed first |
|---|---:|---:|
| Retries after verified initial success (24) | 11 | 19 |
| Retries after clear initial failure (24) | 20 | 22 |
| Retries on distinct gray controls (13 per order) | 0 | 10 |

There were 122 distinct legal replies: 96 real-image questions and 26 gray controls, not 122 robot episodes. The action changed on 10/48 returns. A retry after initial success is **not necessarily a mistake**. A decision is consequential for strict SR only when exactly one of the two actions succeeds. The worker consumed 317.298 s within 384.553 s of host waiting for all questions, including controls. Do not add that time to archived branch clocks or interpret this as deployment Pace.

## What actually depended on the decision?

**No full physical score:** a device check failed on one hold in [197](../codex-197-rua-reoffer-at-return/README.md). We kept its receipt but withheld the whole paired request from outcome comparisons. The following sensitivity analysis is for **46 states, 23 pairs, 22 starts**. The 19 both-success and 19 both-failure states cannot distinguish these actions on strict SR. Among the eight decisive states, five required RETRY and three required HOLD. No tested selector beat always retrying in total successes. An oracle with knowledge of both measured outcomes gets 27/46.

| Selector on the same 46 states | Retries | Learned calls | Gains vs hold | Losses vs hold | Strict | Uniform expectation at this retry count |
|---|---:|---:|---:|---:|---:|---:|
| Always hold | 0 | 0 | 0 | 0 | 22 | 22 |
| Explicit: HOLD first | 29 | 812 | 4 | 2 | 24 | 23.26 |
| Explicit: RETRY first | 39 | 1,092 | 5 | 3 | 24 | 23.70 |
| Acceptance rule: ACCEPT first | 36 | 1,008 | 5 | 3 | 24 | 23.57 |
| Acceptance rule: REJECT first | 40 | 1,120 | 5 | 3 | 24 | 23.74 |
| Always retry | 46 | 1,288 | 5 | 3 | 24 | 24 |

The two explicit menu orders succeeded on the same 23 states, plus one different state each. On the other 21 neither order succeeded. That is why two decisions can flip the outcome without changing the overall success count. The 280 additional projected calls reflect a net increase of ten retries, not a direct measurement of saved wall time.

Counts are projected from measured branches. `Learned calls` counts only the selected continuation policy, excluding the supervisor and the common history. The [earlier observer](../codex-192-rua-learned-return-check/README.md) was asked to accept or reject the return, not to choose an action. Its rule maps `ACCEPT` to hold and `REJECT` to retry. Compared with that rule, the explicit questions changed 7 and 3 decisions respectively on the 46 retained states; in the first order they exchanged one success for another. In the origin-balanced subset of 32 states, the explicit choices yielded 18 and 19 strict successes; the fixed rule yielded 19 in both orders. Support-qualified strict results agreed with strict here. Small, selected, correlated samples do not establish a population advantage or isolate a causal effect of training or architecture.

## Recount without a model or simulator

From the repository root with Python 3.10+, NumPy and Pillow, use a new output folder. The export contains the screened plan and choices, not camera frames. For the last command use `hold_first`, `retry_first`, `accept_first` or `reject_first` to compare individual rules. The standalone scorer needs only the standard library.

```sh
D=experiments/shared/codex-198-rua-return-action-choice
python "$D/actions198.py"
python "$D/compare198.py" --export paired-actions
python -m unittest discover -s "$D"
python -I -S scripts/vla_diag_rua_retry_value.py score paired-actions --pin 4edeaeb67ee36bed048ce9b88d0de7c37d102f5872fe5a32444974f107901e17 --choices paired-actions/hold_first.json
```

## Evaluate another supervisor on your own returns

1. Use the [paired camera manifest](../codex-193-rua-portable-return-panel/README.md) for your own verified **280-tick** returns. Keep the real sensor files private. The 100-tick toy in that guide is not eligible. The action selector sees no labels. A JSONL worker gets `text` and `rgb`, and must reply with the [question digest](../../../scripts/vla_diag_rua_return_check.py) and `answer` (`HOLD` or `RETRY`). Run only trusted commands here; the launcher is not a sandbox.
2. Prepare the [fork plan](../codex-197-rua-reoffer-at-return/README.md) before acting. Use the same original `motion` receipt as `parent` in the fork plan. Freeze each manifest separately. Verify both branches from the exact same returned state. Do not carry over our screen, scores or policy identity.
3. Run the following with your own worker command and unused output directory. `score` on the action panel can also read `--answers decisions/session/answers.json` into a different `--out` directory without querying a model. An invalid action withholds the affected menu's choice file. Do not retry an uncertain request or label missing evidence as failure.

```sh
A=scripts/vla_diag_rua_action_panel.py
V=scripts/vla_diag_rua_retry_value.py
P=$(python "$A" freeze my-returns)
F=$(python "$V" freeze my-forks)
python "$A" run my-returns --pin "$P" --out decisions --worker python my_worker.py
# After both physical alternatives have been verified and recorded in my-forks/branches.json:
python "$V" score my-forks --pin "$F" --choices decisions/result/hold_first.json
```

`actions.json` is an answer audit. Physical outcomes require independently verified `branches.json`. The scorer checks the ticket set, prefix binding, task horizon, action cost and terminal evidence; it cannot authenticate user-submitted command histories or certify the identity of a worker.
