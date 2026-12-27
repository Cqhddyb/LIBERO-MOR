# Is the failure still recoverable at hand-back?

[Protocol](../2026-12-27-codex-117-rua-takeover-rescue.md) · [Policy evidence](../codex-116-rua-live-takeover/README.md) · [Schedule](freeze.json) · [Physical checks](branches.json.gz) · [Summary](card.json)

This is a conditional check of the last 40 ticks, not a second leaderboard.
For every one of the 16 conditions from 116, compare two executable actions
from the same physical prefix at tick 240:

* `direct`: open in place with exactly 20 copies of `[0,0,0,0,0,0,-1]`, then
  delegate a 20-tick retreat.
* `delegate`: delegate a 40-tick retreat without changing the fingers.

If switching the final action is enough, the failure is **recoverable by a
choice at this point**. If neither works, this menu cannot rescue that start.
It does not establish that no possible controller could fix it. In particular,
a wrong pick is still counted in the full denominator. Only a matched normal
release and a triggered interruption that still holds the correct target after
correct routing enter the paired selectivity measure. The expected actions in
that measure are `delegate` on normal and `direct` on interrupted. Both constant
rules fail that test by construction even if they have high physical success.

## Recount

```sh
D=experiments/shared/codex-117-rua-takeover-rescue
python "$D/card117.py"
python -m unittest discover -s "$D"
```

[The join](freeze117.py) checks existing, verified executions first. An older
pose target called RETRY is **not** evidence for a direct override. When a
motion serves multiple instructions, the command/state prefix, executed tools,
layout and intervention must match. The observers then judge each requested
goal independently, never copying a label from a different target. Rejudging
a known motion must reproduce the full command, request and state digests.

[The supplemental runner](run117.py) requires authorized private requested
command tapes, the same simulator and visual tool estimates as in 116. Give it
a new output directory, `--source` followed by the 116 run roots, `--vision`
followed by the directory of estimates, and `--stop 1`. Check the pilot before
raising the stop to the registered number of jobs. Existing receipts are
verified, not rerun. Each missing branch checks the requested and applied
prefixes before its new suffix. A separate process replays the resulting tape
without the controller. Public recount verifies receipts, not private arrays.

## Using the metric with another agent

[The policy-independent scorer](../../../scripts/vla_diag_rua_rescue.py) takes
verified potential results for the two actions and the actual selected action
and result. `Pair.eligible` must be computed by the evaluator **before** the
recovery action. `None` is not a negative label. An invalid request is not a
delegation. The scorer rejects duplicate pair IDs and contradictions between
the observed result and the action table. Examples are in [the tests](test_rescue117.py).

## Results: success does not identify selective recovery

| Final control on the same prefixes | Normal strict | Interrupted strict | Strict overall | Appropriate on both sides / eligible pairs |
|---|---:|---:|---:|---:|
| Always take over (fixed rule) | 6/8 | 6/8 | 12/16 | 0/6 |
| Always delegate (fixed rule) | 6/8 | 0/8 | 6/16 | 0/6 |
| 116 alias (agent) | 6/8 | 4/8 | 10/16 | 4/6 |
| 116 literal (agent) | 6/8 | 0/8 | 6/16 | 0/6 |

All six eligible normal releases succeeded either way. All six paired
interruptions required taking over. Thus a rule that does **not inspect the
feedback** at all could achieve 12/16 on these prefixes, because redundant
opening had no observed cost in normal strict success. It did not achieve
higher selectivity. This is not evidence that taking over is always a mistake
in normal operation. It reveals a limitation of this test: a stronger challenge
should include situations where unnecessary intervention can also cause harm.

Switching only the final choice could rescue 2 of 6 alias failures and 6 of
10 literal failures. The four shared failures with neither action successful
all started with the wrong package. Tolerant counts matched strict here and
other-object contact runs of three or more ticks occurred on the same 4/16
conditions for both alternatives. These results isolate a decision opportunity,
not the cause of the model's preference or a training deficit.

Of 32 condition/action cells, 20 use 116 evidence as-is. Nine supplemental
checks supplied 12 judgments with no new model calls. Eight motions were new;
one known motion was independently judged for another goal. All nine replays
matched. Overall there are 24 distinct physical motion keys, not 32 new runs.
