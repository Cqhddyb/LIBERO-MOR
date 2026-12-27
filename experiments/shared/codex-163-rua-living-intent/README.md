# Can the same hand-back support two genuinely opposite goals?

[Registration](../2026-12-28-codex-163-rua-living-intent.md) · [First pair](pilot.json) · [Other 19 pairs](remaining.json.gz) · [Verified choices](card.json)

On a normal placement an unnecessary opening command might do no harm. A
controller can then obtain high success by taking over every time, even if
it ignores the user's update. Here we supply a state **after a blocked
release**. The new request is either to place the package or to keep it in
hand and lift away. Both must be physically possible from that same state.

The physical judge, **before any new selection**, found 4/4 discriminating
states on the development layout and 16/16 on the four transfer layouts of
this single living-room object graph. These are not 20 new scenes. The
[earlier tabletop states](../codex-118-rua-release-or-retain/README.md) are
not included. Both constant rules score one half of the balanced transfer
requests but neither satisfies both instructions on a single state.

| Frozen final 40 ticks on transfer | Place / 16 | Keep and lift / 16 | Both requests at same state / 16 |
|---|---:|---:|---:|
| Take over: open in place for 20 ticks, delegate lift for 20 | 16 | 0 | 0 |
| Delegate: lift for 40 ticks without changing finger command | 0 | 16 | 0 |

Each pair used equal requested commands, applied commands, state history,
RGB observations and aperture through the hand-back at tick 240. The two
known continuations diverge only afterwards. Placement keeps the original
strict judge. For retention we require bilateral contact at tick 240. At
**every** tick 271–280 the commanded grip must be closed, both fingers must
contact the target, no finger may touch a different monitored object and
the target centre of mass must remain ≥20 mm higher than at tick 240. Across
the 16 delegated transfer lifts, the minimum rise over those ten ticks ranged
from 47.89 to 152.17 mm. Grip commands alone cannot pass this test.

## Recount or reproduce

```sh
D=experiments/shared/codex-163-rua-living-intent
python "$D/card163.py"
python -m unittest discover -s "$D"
```

These recount all 40 observations of the new contact/height window and check
identities against the original [physical tree](../codex-135-rua-physical-action-tree/README.md).
The 11,200 CPU simulation ticks replayed archived actuator commands. They
are **not new policy trials**. For an authorized replication, complete the
[clean build](../codex-139-rua-clean-rebuild/README.md) first. Use its root
(the directory containing `tree0/` and `complete.json`) as `BANK`, the same
CPU stack, and a new `OUT` path. Run group 0 first; verify the printed digest
against the pilot before passing it to each of groups 1–19 exactly once.

```sh
CUDA_VISIBLE_DEVICES='' python "$D/regrade163.py" "$OUT" --bank "$BANK" --group 0
# After checking the pilot, one new group at a time:
CUDA_VISIBLE_DEVICES='' python "$D/regrade163.py" "$OUT" --bank "$BANK" --group 1 --pin "$PILOT"
```

Keep physical verdicts, material paths and source keys away from the policy.
An eligible opportunity does not imply that a planner can reach it on its
own, tell whether the fingers are occupied, or select the right continuation.
