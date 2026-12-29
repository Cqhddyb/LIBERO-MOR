# Two objects, two destinations, four instructions at the same start

[Registration and execution log](../2026-12-29-codex-270-atlas-destination-square.md) · [Receipts: first 8](pilot.json) · [Remaining 342](rest.json.gz) · [Control card](card.json) · [Overlap with measured goals](coverage.json)

**151 of 175 starts have physical demonstrations of all four assignments.** The resulting 604 candidate requests are not policy measurements. The four assignments give two comparisons per object in which only its destination changes. A controller that always separates the objects cannot solve the two shared-destination requests. Changing a destination also changes the required motion; performance differences alone cannot establish language understanding.

| A / B | B to wooden tray | B to basket |
|---|---|---|
| A to wooden tray | `ap-bp` · new | `ap-br` · reused |
| A to basket | `ar-bp` · reused | `ar-br` · new |

## What ran

The population is the [175 neutral physical starts](../codex-264-atlas-tabletop-sorting/README.md) on four surfaces, including failed [split controls](../codex-267-atlas-tabletop-witness/README.md). No replacement, new start or new room. The 350 shared-bin requests each ran once, including the first eight. A separate CPU interpreter replayed the exact actions through the same simulator. All 350 matched across 196,000 ticks of commands, states and events. Replay is not another observation. Only digests and measurement records are distributed, not action tapes. The controller had privileged geometry, placed A then B in two segments of 280 ticks each at 20 Hz, and did not query a policy or use cameras.

| Surface | Shared requests | Native strict | Physical witness | Both shared cells / starts | All four / starts |
|---|---:|---:|---:|---:|---:|
| Main | 90 | 87 | 86 | 41/45 | 41/45 |
| Kitchen | 90 | 86 | 86 | 41/45 | 41/45 |
| Living | 80 | 77 | 75 | 36/40 | 32/40 |
| Study | 90 | 87 | 87 | 42/45 | 37/45 |
| Total | 350 | 337 | 334 | 160/175 | 151/175 |

* Native strict requires both requested predicates and no monitored finger contact on every one of the final ten ticks. Of 338 episodes that reached ten consecutive strict ticks, one did not finish strict. Of 337 with enough follow-up, 333 held for the next 20 ticks. Missing follow-up is not a failure. The separate low-impact criterion passed on 337/350: final goal and target release, at most two robot-contact ticks in union on the mug and unused bin, each within 10 mm and 10° over the episode. Neither bystander exceeded its motion limits here.
* A physical witness additionally requires evidence of both grasps, lifts and transports, direct contact of each object with its designated receiver throughout the last ten ticks, and no opposite-bin predicate then. Three strict episodes lacked this direct support evidence. Shared tray: 171/175 witnesses; shared basket: 163/175. `missing_controls` identifies 16 executed but unwitnessed controls, **not** missing runs. A failed demonstration is not proof that the task is impossible.
* The earlier split runs contributed 339/350 witnesses. Across 175 starts, the histogram for 0, 1, 2, 3, 4 witnessed assignments is 0, 1, 1, 22, 151. The export selects complete starts, not successful cells in incomplete starts. Selection can change difficulty. Do not compare to a full-population model score.

Each axis below has **350** edges, two per start. A correct local placement uses direct support, the requested predicate, no opposite predicate and no finger on that object, throughout the final ten ticks. Local counts do not require success on the other object. The last two columns require joint success at both ends. Edges reuse endpoints and are not independent.

| Change | Changed item correct twice | Fixed item correct twice | Both strict | Both witnessed |
|---|---:|---:|---:|---:|
| A | 341 | 332 | 327 | 324 |
| B | 332 | 341 | 327 | 325 |

## Count tasks without inflating coverage

The [measured inventory](../codex-262-atlas-placement-inventory/README.md) contains 1,518 requests and 350 distinct grounded predicate sets. The full four-cell design has 180 sets (40 absent from that inventory). The 604 exportable requests span **172** sets, of which 134 already occurred and **38** did not (30 shared, 8 split, across 122 requests). Of the 172, 116 have witnesses on all four surfaces and 28 each on two and three. Absence from that inventory does not mean absence from training. This experiment adds **zero** model observations. Camera eligibility, evaluation protocol and the policy intersection remain unmeasured.

## Recount from the repository root

```sh
D=experiments/shared/codex-270-atlas-destination-square
python -B -I -S "$D/independent270.py" full
python -B -I -S experiments/shared/codex-262-atlas-placement-inventory/inventory262.py --out fresh-inventory
python -B -I -S "$D/coverage270.py" fresh-inventory/requests.json
# Execution-side reader and tests use the repository dependencies (including NumPy).
python -B -I "$D/card270.py" full
python -B -I -m unittest discover -s "$D"
```

Use a new directory for each export. The full card's SHA-256 over sorted compact JSON without the line terminator is `1a7f56a702f1994aaba843c6efbba6ea4cc0d77b5597707a8521a6e94fcb6f75`. Public readers check the archived evidence; they do not dispatch or repeat any physical job.
