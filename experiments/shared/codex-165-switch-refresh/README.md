# Does fresh feedback fix the gripper transition?

[Plan, aborted preflight and log](../2026-12-28-codex-165-switch-refresh.md) · [Old predictions](../codex-162-fit-actions/README.md) · [Pilot](pilot.json) · [Remaining receipts](rest.json.gz) · [Card](card.json)

**Refreshing at the switch did not improve the adapted models' total
closure score.** They matched 13/96 directions with either schedule. Once
the teacher had made the first closing move, re-querying gave more correct
predictions over the following three positions. For opening, refreshing at
the switch actually reduced agreement. These are proposed actions on
supplied observations, not attempts by a robot.

## Align the commands before comparing

Let `s` be the first command in the new direction: 65 for closing and 187
for opening (zero-based, 20 Hz). `old` uses the archived query at 61 or
181. `switch` queries immediately before command `s`. `updated` uses both
cameras and state after the teacher executes that command. `stale` uses
the same updated inputs except for the two finger readings, taken one tick
earlier. Within each edge all four use the old full noise tensor. A new
query time also changes which positions of the chunk and noise are scored.
**Only `updated` versus `stale` isolates finger feedback.**

Entries count correct command positions, with complete windows in parentheses.
The four-position window is `[s,s+4)`; its final three positions are
`[s+1,s+4)`. Do not count the two windows as independent evidence.

| Model and event | Windows | Four: old | Four: switch | Three: old | Three: switch | Three: updated | Three: stale |
|---|---:|---:|---:|---:|---:|---:|---:|
| Unique base, close | 12 | 48 (12) | 31 (6) | 36 (12) | 25 (8) | 27 (8) | 27 (8) |
| Unique base, open | 12 | 48 (12) | 47 (11) | 36 (12) | 36 (12) | 35 (11) | 35 (11) |
| Adapted, close | 24 | 13 (1) | 13 (1) | 12 (3) | 9 (1) | 38 (8) | 38 (8) |
| Adapted, open | 24 | 96 (24) | 59 (10) | 72 (24) | 49 (11) | 50 (10) | 50 (10) |

The three adapted arms each use eight demonstrations of **supervised**
targets. Every one of the 12 demonstrations occurs twice, under different
weights. There are just six starts. Per-arm comparisons below use the exact
same eight examples for the baseline and its adaptation, not a pooled
baseline. Scores are `switch → updated` over 24 positions per cell.

| Withheld during adaptation | Base close | Adapted close | Base open | Adapted open |
|---|---:|---:|---:|---:|
| Alphabet soup | 13 → 15 | 5 → 18 | 24 → 24 | 14 → 14 |
| BBQ sauce | 21 → 23 | 1 → 7 | 24 → 23 | 18 → 18 |
| Butter | 16 → 16 | 3 → 13 | 24 → 23 | 17 → 18 |

Across the 24 adapted windows per edge, the closing change gained 29 and
lost 0 positions; the opening change gained 12 and lost 11. Delaying only
the fingers changed **at least one** clipped action component at all 216
paired positions (36 model–example pairs × two switches × three positions),
but changed **none** of the direction judgments. Adapted mean absolute
changes in the gripper channel were 0.00443 closing and 0.000348 opening
(normalized commands). The card includes all seven axes. Equal scores do
not imply identical commands, unused sensors or equal physical outcomes.

## Recount or use the scorer

From the repository root with Python 3.10+ and NumPy:

```sh
D=experiments/shared/codex-165-switch-refresh
python "$D/card165.py"
python -m unittest discover -s "$D"
```

The public recount joins the pinned compact records with the old predictions'
receipts. It is not a fresh model run. The [runner](run165.py) reused 72
windows and made 216 new offline predictions after verifying the old noise
stream. A separate CPU process re-read and scored the private arrays. No
new physical episodes, training, OOD scores or causal architecture claims.
The [supervised control](../codex-152-target-rotation/README.md) still fails.

For a new policy, declare the transition and gripper sign convention first.
Use decoded native commands, not raw network coordinates. Pass `(4,7)`
arrays for the first two windows and `(3,7)` for the last two. The
[scorer](../../../scripts/vla_diag_switch_refresh.py) clips to `[-1,1]`;
zero does not earn either sign. Group only like events and schedules.

```python
from scripts.vla_diag_switch_refresh import measure, summarize

row = measure(True, old_close, switch_close, updated_close, stale_close)
print(summarize([row]))  # positive closes in this controller
```
