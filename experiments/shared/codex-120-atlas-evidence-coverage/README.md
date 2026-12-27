# Atlas: what has been tested, rather than generated?

```sh
python experiments/shared/codex-120-atlas-evidence-coverage/coverage120.py
```

Python 3.10+ and NumPy. Rechecks the published per-row evidence and hashes;
no rendering, GPU, calls, new trajectories or access to the original sealed
suite. This is a snapshot at the end of experiment 119, **not a live total**.
[Plan](../2026-12-27-codex-120-atlas-evidence-coverage.md) · [Coverage](coverage.json) · [Per-graph audit](graphs.json).

| Transfer evidence | Graphs | Starts | Graph × assignment | Predicate sets | Requests |
|---|---:|---:|---:|---:|---:|
| Generated, syntax checked and parser count matched | 180 | 900 | 1,080 | 210 | 5,400 |
| Privileged two-object control attempted | 180 | 180 | 360 | 180 | 360 |
| Privileged two-object control passed | 180 | 180 | 348 | 180 | 348 |
| Both opposite assignments passed at the same start | 168 | 168 | 336 | 180 | 336 |
| Clean native SmolVLA | 1 | 5 | 4 | 4 | 20 |
| Clean native TBD-VLA | 20 | 24 | 80 | 30 | 96 |
| Shared exact requests, independent of model | 1 | 5 | 4 | 4 | 20 |

A scene graph is one of 45 object pairs on one of four workspaces, **not a
room asset**. A task within it assigns objects to receivers. A semantic goal
is the sorted target predicate set: a basket and a wooden tray do not merge.
Changing only layout changes a request, not its goal. A 5,400-entry parser
count is not 5,400 rollouts. Paired reset checks passed on 887/900 starts;
828/900 passed the combined layout and sightline screen. This is not an RGB
observation guarantee on another renderer. New runners still have to verify
both actual handovers before scoring.

The two native panels comprise **116 distinct model–requests with replay
receipts**, but only 96 distinct requests. The four reused rows of [110](../codex-110-atlas-four-workspaces/README.md)
are counted once. Exact request intersection is not necessarily device,
timing or sensor equivalence. Do not pool agents, faults, aliases, zero
controls or the [privileged controls](../codex-031-atlas/README.md#at02f--physical-coverage-of-the-dual-transfer-bank)
into these counts. None of these native panels tests a two-object conjunction.

Of the 168 paired control starts, 18 overlap native single-goal graphs and
150 add untested graphs covering 160 dual semantic goals. Of the remaining
12 graphs, each has just one successful direction; the other failed support.
They remain in `graphs.json`. A control failure is not proof of impossibility.
The independent **fixture** bank has 290/480 admitted starts on 12 graphs;
this is reset evidence only, not 290 new manipulation tasks or model scores.
