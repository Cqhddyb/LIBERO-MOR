# Physical branch bank for Tree-40

[Registration](../2026-12-27-codex-135-rua-physical-action-tree.md) · [Sources](freeze.json) · [Leaves](leaves.json.gz) · [Summary](card.json)

One living-room object graph, five layouts, two flat packages, a plate and a
basket. The evaluator holds back the disturbance and judgments. The selectors
can choose either package at 0, either destination at 140, and a direct open
followed by a lift or just a delegated lift at 240. Each episode ends at 280.
The last declaration has no physical effect. The bank covers **the entire
binary menu**, not arbitrary programs, invalid commands or user-defined skills.

| Layer | Count | What it represents |
|---|---:|---|
| Original conditions | 40 | Five layouts × two orders × keep/correct × normal/interrupted |
| Physical paths | 80 | Five layouts × two pickups × two placements × two disturbances × two last actions |
| Distinct RGB pairs | 135 | 5 initial, 10 after picking, 40 at hand-back, 80 final |
| Verified goal labels | 320 | Each path measured for each of four requested goals, **not** separate episodes |

We found 55 previously executed command streams. For the 25 missing paths
we reused the first 240 requests from the opposite action and generated only
the last 40 commands. Each path was measured with four simultaneous
observers. The independent child replayed commands without a planner,
renderer, skill or Hybrid, checking every state, the contact process,
openings and physical verdicts. A separate check compared all 90 prior
bindings from experiments 130, 131, 132 and 134, including the observations
of both interactive experiments. This counts some paths more than once;
there are **80** distinct command/state streams and zero new agent runs.

On 60 paths one requested goal was strictly achieved. No other requested
goal was strictly achieved on those paths. These are checks of the bank,
**not** a success rate of any particular policy. Never compute the agent's
score by looking up the goal it chose instead of the goal it was given.

## Verify without running simulation

```sh
D=experiments/shared/codex-135-rua-physical-action-tree
python "$D/freeze135.py"
python "$D/card135.py"
python -m unittest discover -s "$D"
```

Use Python 3.10+, NumPy and Pillow. The public recount checks receipt
identities and consistency, not private command files or sensor bytes.
[The builder](physics135.py) supports replay from original tapes (`--group`)
or independent generation from the pinned skill predictions (`--rebuild`).
Do not substitute a different render, policy or motion on hash failure.
In the published run `--group` used private source tapes. For a fresh
reproduction without them, generate the [two-view estimates](../codex-130-rua-stereo-transfer/README.md)
from standard assets, using exactly that Linux software EGL environment.
With `DEV` and `TRANSFER` set to the corresponding roots and `BANK` a fresh
empty directory, build groups in order:

```sh
for i in $(seq 0 19); do
  python "$D/physics135.py" "$BANK/tree$i" --rebuild "$i" --dev "$DEV" --transfer "$TRANSFER" || exit 1
done
```

Keep all raw frames and receipts on the evaluator side. A changed packet
or leaf is **not** interchangeable with the published evidence. This is a
small development panel with known tasks, not a sealed generalization test.
