# Did the robot actually finish both placements?

[Registration](../2026-12-28-codex-189-atlas-low-robot-witness.md) · [Roster](plan.json) · [Pilot](pilot.json) · [Remaining 172](rest.json.gz) · [Summary](card.json) · [Controller](../codex-031-atlas/robot_witness.py)

**82 of 90 admitted starts have two physically demonstrated solutions, one for each opposing instruction.** These are privileged controls for the [low-workspace bank](../codex-187-atlas-low-workspaces/README.md), not policy rollouts. No model sees this controller, its plans or its input geometry. The other eight starts each have one witness. Missing the second witness does not prove that the second instruction is impossible.

| Workspace, second receiver | Starts | Strict / controls | Verified motion and support / controls | Both instructions witnessed / starts |
|---|---:|---:|---:|---:|
| Coffee table, basket | 10 | 20/20 | 20/20 | 10/10 |
| Coffee table, wooden tray | 14 | 27/28 | 26/28 | 12/14 |
| Floor, basket | 33 | 63/66 | 63/66 | 30/33 |
| Floor, wooden tray | 33 | 63/66 | 63/66 | 30/33 |
| **Total** | **90** | **173/180** | **172/180** | **82/90** |

The fixed controller planned once from collision geometry at handover. It moved each object for 280 physical ticks, without editing the state or resetting between objects. Each segment required bilateral grasp, a lift of at least 30 mm and carrying the object at least 100 mm horizontally. In the last ten ticks both requested predicates and their physical support contacts had to persist, neither reversed predicate could hold on any tick and no object could be in finger contact. Replays in separate CPU processes reproduced all 180 action and state streams and event receipts.

**Why one strict completion did not qualify.** In zero-based row 30 (soup to plate, milk to wooden tray), the milk predicate held in all ten final samples. Direct contact with the tray was absent on the first of them. The contact code was `1333333333`, not ten `3`s. A predicate-only check would have missed this distinction. We retained the strict score and withheld that physical witness. We did not move the window.

There are 21 same-receiver pairs across the two workspaces, and ten object pairs with both solutions in all four workspace–receiver cells. The 164 paired controls cover 122 distinct predicate sets already defined by Atlas. The 90 visibility exclusions from the first 180 candidates stay excluded. A policy study must bind the actual low-workspace reset and camera receipts and report its own attempts and failures. Do not use this as a new VLA or RUA score.

## Recount without simulation

```sh
D=experiments/shared/codex-189-atlas-low-robot-witness
python "$D/card189.py" --out new-paired-witness-directory
python -m unittest discover -s "$D"
```

The export contains an evaluator-only index for the 82 paired starts. The [runner](run189.py) uses the **new** scene files, seeds and handover hashes for the simulation. The old scoring routine accepts only its original vocabulary indices; `signature` proves entity names, the six assignments and predicates are identical before passing it the names. It does not import the old workspace as the environment. No historical control was repeated.

A physical replication requires the asset and stack checks in [187](../codex-187-atlas-low-workspaces/README.md), CPU only, no policy or camera. In a new directory with CUDA visibility disabled, run `run189.py --root NEW --workers 4`, verify the eight pilot receipts, then `run189.py --root NEW --workers 12 --pilot-pin PILOT_SHA256`. Use the canonical hash of the pilot JSON without its trailing newline. A resumed run must never overwrite or retry an unresolved action.
