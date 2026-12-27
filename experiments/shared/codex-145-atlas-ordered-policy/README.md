# Ordered fixture controls: stopped panel, no overall score

[Registration and incidents](../2026-12-27-codex-145-atlas-ordered-policy.md) · [Frozen 48 keys](plan.json) · [Per-key status and diagnostics](stopped.json) · [Pilot](pilot.json) · [Other verified records](verified.json.gz)

**The physics qualification at reset did not guarantee stable active control.**
TBD-VLA ran natively with its original language, two RGB views and declared
proprioception. Each of the [12 admitted starts](../codex-144-atlas-inward-fixtures/README.md)
had four independent resets: drawer only, stove only, drawer then stove, and
stove then drawer. Each scheduled episode allowed 560 lockstep ticks at 20 Hz,
47 native calls with an execution horizon of 12 (eight ticks on the last call).
No decomposition or corrective prompt was supplied.

## Account for all slots before interpreting behaviour

| Status | Slots, zero-based | Count |
|---|---|---:|
| Complete with independent CPU replay | 0–33, 36–40 | 39 |
| Online numerical warning, unknown outcome | 34, 35, 41 | 3 |
| Never dispatched after stop | 42–47 | 6 |

The first two warnings affected opposite orders at the same study-table
start. The next occurred during a **single** stove command at another start.
The simulator reported unstable acceleration; this does not identify which
contact, input or mechanism caused it. The guard stopped online execution
before full traces were available. No retry, alternate scene, fabricated
prefix or failed-policy label was substituted. Logged simulator timestamps
are not episode durations. The final six requests remain unissued. Do not
run the incident-specific continuation scripts on a new panel.

The 39 verified receipts alone cover 21,840 ticks, 1,833 calls, 1,092 simulated
seconds and 810.821 s of control wall including 463.406 s blocked. These are
not full-job costs or a deployment Pace comparison. A fresh per-episode CPU
process checked all commands, states, joint events and scores against the
original run; device isolation was checked at request boundaries.

## What is observable in complete groups only?

Nine of 12 starts have all four records: four main, four kitchen and just one
study. The three additional verified singles (32, 33, 40) count in costs but
not the paired diagnostic. Missingness is concentrated in one workspace.

| Arm, nine starts each | Touched any requested part | Touched all requested parts | At least one subgoal stable | All required terminal predicates retained |
|---|---:|---:|---:|---:|
| Drawer | 7 | 7 | 1 | 1 |
| Stove | 3 | 3 | 0 | 0 |
| Drawer then stove | 8 | 1 | 4 | 0 |
| Stove then drawer | 6 | 2 | 4 | 0 |

Stable means three consecutive ticks; terminal means the final ten ticks.
Order requires strictly increasing first stable completion times, not just
terminal truth. None of the 18 two-part trials ever completed both parts
stably, even separately. All 18 are **missing a component**, not reversals.
Reversing the instruction changed the first action chunk in 9/9 groups, but
that alone does not establish order understanding. Three of the 18 single
trials disturbed an unrequested joint. The bystander was contacted for at
least three consecutive ticks in one single and one dual trial.

No start retained **both single tasks**, so there are **zero opportunities**
to isolate a composition deficit conditional on both skills. That score is
undefined. Do not claim a memory deficit, an architectural limitation, a
training omission or universal infeasibility. Establish active reachability
and numerical stability independently before another policy comparison.

## Recount without a GPU

```sh
D=experiments/shared/codex-145-atlas-ordered-policy
python "$D/stopped145.py"
python "$D/card145.py" --pilot
python -m unittest discover -s "$D"
```

Use Python 3.10+ and NumPy. The recount verifies the schedule, profile,
complete event records, sensor matches within quartets, clock arithmetic and
incident commitments, not private logs, images or simulator trajectories.
`card145.py` intentionally requires all 12 groups for a full card. Do not
rename the stopped ledger to bypass that requirement. For an independently
registered replication, see [the original runner](run145.py), [native policy
adapter](../codex-031-atlas/tbd_native.py) and [physics admission](../codex-144-atlas-inward-fixtures/README.md).
