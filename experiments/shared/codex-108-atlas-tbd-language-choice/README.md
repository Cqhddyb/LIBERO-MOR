# Which object or destination did the policy follow?

[Registration](../2026-12-27-codex-108-atlas-tbd-language-choice.md) |
[Schedule](plan.json) | [Development](development.json.gz) |
[Other starts](other_starts.json.gz) | [Language card](card.json)

The native TBD-VLA receives a complete utterance at every replan. It has no
clarification action. A sentence containing a correction is **not** a change
of mind partway through execution. The two question types need different
answers from the evaluator:

1. **Correction:** the initial clause names the wrong package or destination.
   The last clause resolves it. Compare the resulting trajectory to the clean
   request for that final goal at the same start. Report the original and
   corrected physical placements, not just a change in commands.
2. **Two valid options:** the instruction explicitly allows either. The two
   mention orders use exactly the same physical setup. There is **no intended
   member**. Report none/one/both completed. Compare actual choices only if
   both orders produced one supported option. No arbitrary strict score, no
   inference that doing nothing is a deliberate refusal.

A supported placement requires both the environment predicate and direct
object-receiver contact on every one of the last ten ticks. This is different
from terminal `strict` (goal maintained with no monitored finger contact) or
`tolerant` (maintenance, release and minimal collateral disturbance). The
`neither` category on corrections means neither mentioned placement was
supported; another placement or an earlier completion can still have occurred.

## Verify

```sh
D=experiments/shared/codex-108-atlas-tbd-language-choice
python "$D/card108.py" --dev
python "$D/card108.py"
python -m unittest discover -s "$D" -q
```

Python 3.10+, NumPy. The public checks reconstruct request identities,
command and state digests, terminal predicates and counters, and clocks from
receipts. They do not download models, rerun physics or reconstruct private
camera images. During live evaluation, [the client](language108.py) checks
each policy-bound instruction, records the sent packet and non-language
digests, and requires matched initial observations per start. The host checks
the frozen AT08s handover and both cameras. The original adapter rejects
language over its token limit. Each independent CPU replay uses the actual
280 actions and compares physical states and terminal outcomes, not RGB.
The [runner](run108.py) needs the pinned AT08s model and simulator; it refuses
an existing trial directory. Do not resubmit the reused clean controls.

## Results

| Explicit goal | Strict (lost / gained vs clean) | Tolerant | Supported final choice only | Supported superseded choice only | Neither |
|---|---:|---:|---:|---:|---:|
| Clean (shared reference) | 3/20 | 4/20 | 4/20 | depends on foil | depends on foil |
| Correct package | 5/20 (1 / 3) | 5/20 | 5/20 | 4/20 | 11/20 |
| Correct destination | 4/20 (1 / 2) | 4/20 | 4/20 | 3/20 | 13/20 |

No two-option completion occurred. Clean controls already completed the other
package in 5/20 and the other destination in 1/20 when judged against the
corresponding foil. Ending on the first-mentioned alternative is therefore
not by itself evidence of following the first clause. More successes in a
small, low-baseline comparison do not show that making a correction helps.

| Two valid options | Any allowed placement | Pairs with one placement in both orders | Same physical choice within these pairs |
|---|---:|---:|---:|
| Either package | 10/20 | 5/10 | 5/5 |
| Either destination | 5/20 | 1/10 | 1/1 |

Every mention reversal changed the first action chunk, yet all six comparable
pairs kept their physical choice. **All five supported destination choices
were the plate**, not the basket. The three destination pairs where just one
order succeeded do not enter the 1/1 choice-consistency denominator. There
is not enough evidence to claim order invariance or a semantic preference.

80/80 independent physical replays matched. In 22,400 control ticks there
were 1,920 fresh calls. Wall / simulated / blocked times were 872.589 /
1,120.000 / 487.799 seconds (lockstep). One scene, five related layouts,
not independent new environments. No evidence about training exposure.
