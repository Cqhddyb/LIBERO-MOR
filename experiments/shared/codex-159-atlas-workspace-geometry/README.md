# Shared seeds do not give the robot the same task geometry

[Registration](../2026-12-28-codex-159-atlas-workspace-geometry.md) · [Schedule](plan.json) · [Pilot](pilot.json) · [Remaining handovers](rest.json) · [Diagnostic card](card.json)

**No matched triple qualified for an active comparison.** These are 24 reset measurements (720 neutral ticks), not policy trials. The [previous warning panel](../codex-156-atlas-actuated-quartets/README.md) stays closed. We never used its commands or retried its failed slots.

Eight groups cross two cabinets, two inward layouts and two seeds per combination. All three work surfaces in each group receive the same seed and the same request: open the top drawer and then turn on the stove. We retained the original placement regions, including the wider bystander region on the main table. No initial positions, joint angles or physics parameters were corrected.

| Surface | Original reset checks passed | Negative distance inside cabinet | Involves requested drawer | Joint outside limits | Robot–background negative distance | Strictly eligible |
|---|---:|---:|---:|---:|---:|---:|
| Main | 5/8 | 8/8 | 4/8 | 0/8 | 0/8 | 0/8 |
| Kitchen | 5/8 | 8/8 | 4/8 | 0/8 | 0/8 | 0/8 |
| Study | 5/8 | 8/8 | 4/8 | 0/8 | 0/8 | 0/8 |

The four initial fixture joint values were identical within all eight triples. After 30 neutral ticks, groups 0, 3 and 5 lost the required closed predicate on the middle drawer on every surface. All 24 handovers had a negative distance on **at least one** moving drawer, including the 15 that passed the original checks. Counts overlap. The native close predicate and a legal joint value do not rule out contact overlap.

## What changes across workspaces?

Relative to the robot base, the upper handle and stove knob on the study desk were **110 mm lower on the world X axis and 33 mm lower on Z** than on the main table, in all eight triples. The differences were the same relative to the gripper. Kitchen and main matched on both landmarks. Values are reported at micrometre precision or finer; see `offset_range_mm_vs_main` in the card. The bystander did not match even between kitchen and main. Never interpret a workspace switch as a purely visual perturbation without a separate geometry check.

These signed contact distances are sampled **at handover**, not over the subsequent motion. They do not identify the cause of a numerical warning, establish reachability or justify excluding a failed model trial. The stricter screen is prospective. No threshold change, replacement starts or exceptions for the unrequested drawers.

## Recount or adapt

From the repository root with Python 3.10+ and NumPy:

```sh
D=experiments/shared/codex-159-atlas-workspace-geometry
python "$D/card159.py"
python -m unittest discover -s "$D"
```

The [standalone check](../../../scripts/vla_diag_fixture_screen.py) consumes four positions and limit pairs (three drawers in metres, then knob in radians), cabinet contacts, robot–background distances in metres and the original exclusion reasons. Missing measurements are not empty lists. `gate159.py` obtains these inputs from the simulator, not from the agent. `card159.py` verifies both published evidence files and rebuilds every inclusion decision without simulation. For a separate registered replication on the [reference CPU stack](../codex-143-atlas-fixture-quartets/README.md), use `gate159.py --pilot NEW_DIR`, verify its bytes and bind that pilot before `--rest OTHER_DIR --pin PILOT_SHA256`. Never overwrite an existing attempt.
