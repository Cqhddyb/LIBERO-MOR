# Can a tool agent tell whether the job is done?

[Preregistration](../2026-12-27-codex-104-rua-terminal-goal-check.md) | [Inputs](inputs.json) | [New replies](decisions.json) | [Card](card.json)

**An agent that seldom says DONE can have zero observed false declarations
while missing most successes.** The [online Qwen3-VL-8B run](../codex-100-rua-atlas-8b-live/README.md)
ended in strict success 25/40 times. The agent declared only four of those. We
use the distinction in [RoboRSIBench's ASPIRE interface](https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/policy-library/aspire/)
between the agent's declaration and the terminal check. Our host uses the
Atlas physical verifier, not RoboRSIBench's task implementation or score.

## Two complementary checks

1. **Same physical state, different request.** Keep both terminal cameras,
   opening, three requested tools, original update, question and decoding fixed.
   Change just the package or just the initial destination; resolve the same
   update against the new request. For each question, use the original ten-tick
   predicate window for that package/destination and require no monitored finger
   contact. Rechecking the original question must reproduce the original strict
   label. The 80 new responses are read-only classifications. They are not
   `done()` events, interventions on completed trials or additional rollouts.
2. **Same request and tool choices, different physical outcome.** Match the
   original 20 normal/interrupted pairs by start, original instruction, update
   and the entire three-tool request sequence. 16 pairs match; four took
   different recovery actions. Within the 16, the final check changes in 11.
   The paired images and opening may differ. No additional calls are needed.

Only a change in the physical label requires a change in answer. Count both
sides correct, not just a change. Invalid answers are not successes or correct
rejections. No opportunities means NA. The same starts appear in multiple
contrasts: do not pool the denominators.

| Contrast | Both right when check flips | Both right when unchanged |
|---|---:|---:|
| Ask about the other package | 2/27 | 13/13 |
| Ask about the other destination | 4/25 | 15/15 |
| Original normal vs interrupted, same requested tools | 0/11 | 3/5 |

For the package swap, 25 positives became negative **and two negatives became
positive**: the robot had moved the other package. The agent missed both new
positives. Two original DONE answers persisted on wrong-package questions.
All 40 alternate destinations were negative; the agent answered FAILED every
time, so 40/40 on that question alone is not evidence of discrimination. In
the 11 matched normal/interrupted pairs whose checks differed, every answer
was FAILED on both sides. No invalid responses occurred.

This is one tabletop and five related starts, not an estimate of generalisation.
The model sees terminal observations, not the verifier's ten-step history.
A goal change may conflict with a tool name. We cannot separate perceptual
ambiguity, conservative reporting, reliance on tool history and other causes
from these observations. In particular, a correct contrast does not prove
visual grounding; nor does it establish a training or architectural cause.

## Recount and use with another policy

From the repository root, Python 3.10+, NumPy and Pillow:

```sh
D=experiments/shared/codex-104-rua-terminal-goal-check
python "$D/terminal_card.py"
python -m unittest discover -s "$D" -q
python scripts/vla_diag_rua_audit.py
```

[The scoring module](../../../scripts/vla_diag_rua_completion.py) is independent
of this task, policy and simulator. Use it **after** validating the action
trace, the check and the identity of each paired input. Report exclusions and
coverage separately. Do not turn unavailable states into negative labels.

```python
from scripts.vla_diag_rua_completion import completion, contrast

# Illustrative, not measured: one hit, one missed success and one false alert.
report = completion([(True, 'DONE'), (True, 'FAILED'), (False, 'DONE')])
# One matched pair with opposite true labels. A constant answer fails it.
paired = contrast([((True, 'FAILED'), (False, 'FAILED'))])
assert report['verified_done']['n'] == 1
assert paired['flipped']['both_correct']['n'] == 0
```

For a new policy, register a new parent, model gate and packet manifest. The
[builder](terminal_probe.py) binds the private `query-3.bin` records by digest
to the source, hashes model-visible inputs and skips archived answers. It sends
no outcome, hidden state or condition ID. A pending request is never silently
retried. This experiment used 80 offline gateway calls, 24,880 input and 160
output tokens, 174.194 s model time and 179.349 s host wait, with no new
physics steps. Those times describe inference, not robot deployment. Public
recount validates the ledgers; it does not regenerate private images or rerun
the model. No official ASPIRE program synthesis or paid gateway was used.
