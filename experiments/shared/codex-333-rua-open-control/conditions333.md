# Did takeover improve, or did the alternative get worse?

**先看同一个控制方式有没有进步，再看方式之间的差距。** 不能只比干预前后两根柱子的高度。以下命令复核同一任务在两个条件下的全部四种权限，不需要权重、模拟器或新轨迹。

```sh
D=experiments/shared/codex-333-rua-open-control
python -B -I "$D/conditions333.py" --example hold2 --text
```

Python 3.10+ with NumPy, run at the repository root. Drop `--text` for JSON. The example verifies the [physical recordings](../codex-339-rua-visual-handover/hold.md) before extracting either sensor comparison. `hold1` and `hold2` **reuse the same clean reference**. There are 16 clean trials plus 32 disturbed trials in total, not 64 independent trials.

## Read one comparison

Two controllers propose at the same time. A lets the upper controller drive, B always accepts the skill, C fixes the writer for 20 ticks and D allows the upper controller to take back the last ten. In `hold2`, both controllers received an old measurement of hand y at ticks 150 and 160. The task, physical start, camera cadence, command budget and controller identities did not change.

| Strict completion | Clean | Two stale readings | Changed requests |
|---|---:|---:|---|
| A | 4/4 | 4/4 | None |
| B | 2/4 | 2/4 | None |
| C | 3/4 | 2/4 | Lost the swapped basket |
| D | 3/4 | 3/4 | None |

**D beat C on one more request, but D did not get better.** The basket instruction on the exchanged layout changed from `1011` to `1001` in ABCD order. The arm that lost its success was C. D retained its original success over B, including under the longer gap. On the exchanged plate both mixed controllers failed throughout. With just one stale reading (`hold1`) none of the strict outcomes changed. This is a small control example on two physical starts, not a population effect or a causal claim about a learned architecture.

## How to read the card

`by_permission` compares a single arm before and after. A gain is a recovered failure and a loss is a dropped success. Their denominators are respectively *before failures* and *before successes*. An empty denominator is `null` (`n/a`), not 0%.

`relative_to_reference` compares two arms within each condition. For C→D, a win means **C failed and D passed**. Rows of `before_to_after` describe their old relationship; columns describe their new one. The complete 4×4 matrix accounts for every request, including ties and reversals. New wins have three possible origins:

| Before (C, D) | After (C, D) | Interpretation |
|---|---|---|
| 0, 0 | 0, 1 | D improved; C still failed. |
| 1, 1 | 0, 1 | C deteriorated; D still succeeded. |
| 1, 0 | 0, 1 | Both changed in opposite directions. |

A lost win can likewise mean the reference caught up, the candidate fell back, or both reversed. Retention uses the number of old wins, **not** the number of grants, commands or new wins. In `by_request`, `first_packet` and `first_command` are the first differing zero-based decision and actuation ticks across conditions for the same permission. A missing difference is `null`. The observations may diverge after actions change. Report the entire paired set, not just changed commands. Strict and low-impact results are separate; the latter is not guaranteed to include every strict success.

## Use your own deterministic controller pair

1. Before action, have the organizer freeze both registrations for each ordered request. Keep an independent commitment to the common physical handover (including initial observations), **not** a condition-specific trial key. Commit the `roster` and retain `oc.pin(roster)` separately. The `sensor` mode changes only the registered start tag for a **post-initial** sensor intervention, keeping both actors fixed. The `motor` mode changes both actor identities together and keeps the registered start fixed. Do not mix different pairs of actors within a condition. Neither mode permits a different instruction or physical start.
2. Independently verify physical reset, intervention, executed commands, task judgment and replay for both complete quartets. Build each `case` exactly as in the [single-condition reader](paired333.md). Take handover digests from the actual receipts. The same digest must match both sides and the precommitted roster. Seal the two-sided `panel` separately. For example, inside the organizer's loop:

```python
# Before collection: roster = dict(schema='matched-condition-change-v1', mode='sensor', requests=[])
roster['requests'].append(dict(handover=expected_start, before=oc.pin(reg0), after=oc.pin(reg1)))
# After independent judgment: panel = []
panel.append(dict(before=dict(handover=verified_start0, case=case0),
                  after=dict(handover=verified_start1, case=case1)))
```

3. Export the roster and panel as JSON. Digests are over decoded values using `oc.pin`, not file bytes. Use the full, independently retained digests, not values provided by the participant.

```sh
python -B -I "$D/conditions333.py" --roster roster.json --plan "$PLAN" --panel panel.json --seal "$SEAL"
```

The [reader](conditions333.py) rejects incomplete or mismatched quartets and inconsistent verdicts for identical physical commands. Sensor trials must have identical proposals on identical input histories. Motor trials must receive identical packets until command histories diverge. Commitments cannot establish the true start, exclusive intervention, model identity, physical accuracy or independence of a submitted replay. These require a trusted host. Do not use the reader to infer effects of actuation disturbances, state changes, stochastic rollouts, initial camera shifts or real-time deadlines. There is no single overall score.
