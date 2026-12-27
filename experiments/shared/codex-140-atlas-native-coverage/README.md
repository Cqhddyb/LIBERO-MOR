# How much of Atlas has an actual clean policy result?

[Registration](../2026-12-27-codex-140-atlas-native-coverage.md) · [Inventory](coverage.json) · [Per-graph index](graphs.json)

```sh
python experiments/shared/codex-140-atlas-native-coverage/coverage140.py
python -m unittest discover -s experiments/shared/codex-140-atlas-native-coverage
```

Python 3.10+ and NumPy. This snapshot rechecks the [original inventory](../codex-120-atlas-evidence-coverage/README.md),
the [workspace panels](../codex-110-atlas-four-workspaces/README.md) and the
[dual reference layer](../codex-121-atlas-dual-transfer/README.md) including
all four partitions. No simulation, inference or additional trials. A result
can be counted here even if the policy failed. These are not success counts.

| Clean native evidence | Workspaces | Object graphs | Starts | Graph × task | Distinct goals | Requests |
|---|---:|---:|---:|---:|---:|---:|
| Candidate bank, parsed only | 4 | 180 | 900 | 1,080 | 210 | 5,400 |
| SmolVLA single | 1 | 1 | 5 | 4 | 4 | 20 |
| TBD-VLA single | 4 | 20 | 24 | 80 | 30 | 96 |
| TBD-VLA dual | 4 | 89 | 89 | 178 | 178 | 178 |
| Either policy | 4 | 99 | 103 | 258 | 208 | 274 |
| Both policies, exact request | 1 | 1 | 5 | 4 | 4 | 20 |
| No measured request in this unit | 0 | 81 | 797 | 822 | 2 | 5,126 |

One workspace can have multiple object graphs; **99 graphs are not 99 rooms**.
A request is `(graph, layout, assignment)`. A goal is the sorted set of
requested predicates, not a paraphrase, scene or seed. The two models give
294 distinct model–request records on 274 requests. The 20 shared requests
and the four 110 reuses are counted once at their respective levels. The two
missing goals come from the single excluded dual pair. The remaining 5,126
requests include unscreened and rejected starts; this is a gap to the parser
inventory, not a runnable backlog. No trained/unseen distinction is inferred.

| Workspace | Graphs | Starts | Graph × task | Distinct goals | Requests | Model–requests |
|---|---:|---:|---:|---:|---:|---:|
| Kitchen | 26 | 26 | 66 | 66 | 66 | 66 |
| Living | 26 | 26 | 64 | 64 | 64 | 64 |
| Main | 23 | 27 | 64 | 64 | 80 | 100 |
| Study | 24 | 24 | 64 | 64 | 64 | 64 |

Do not sum goals across rooms. No zero controls, privileged witnesses,
fixture resets, perturbations, instruction variants or RUA results enter.

## Can we isolate a failure to combine two demonstrated skills?

**Not from the joint floor alone.** The control below asks whether TBD-VLA
has a clean single-goal record for each component, not whether it passed it.
Of 178 dual instructions, 20 have both individual requests on the same object
graph, layout, reset trajectory, handover state and initial front/wrist images.
The other 158 have neither. Requiring the same synthetic policy response
profile as well leaves only four with both matches, 173 with neither and one
with an unknown profile for one component. The original single tasks ran for
280 ticks, the dual tasks for 560. Initial RGB matches do not equal identical
subsequent observations, and the profile is not a proof of equal runtime.

In `graphs.json`, each single request is `[layout, goal]`. A dual entry has
one `controls` vector for each of its two assigned components, in sentence
order. Vector entries are cumulative in `coverage.json`'s `layers` order;
`null` is unknown and `false` means that level is not met. No missing control
is imputed as a failure. Slots are descriptive, not an authorization to run.
