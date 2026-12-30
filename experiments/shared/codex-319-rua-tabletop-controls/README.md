# Does the supervisor need to change its decision?

[Registration](../2026-12-31-codex-319-rua-tabletop-controls.md) · [Return images](../codex-318-rua-tabletop-frames/README.md) · [Receipts](pilot.json.gz) · [Counts](pilot-card.json) · [Independent reader](read319.py) · [Host](run319.py)

## Remaining 160 resets: an endpoint tie hides 266 reversals

[All remaining controls](rest.json.gz) · [Independent counts](rest-card.json)

Each reset starts with two first deliveries, then four physical continuations per delivery. All 1,280 continuations ran for 840 ticks. A separate process replayed the same 1,075,200 ticks. Interpret each hand-back under two instructions: 640 **positions**, not independent tasks. The pilot below is disjoint. Use the roster order, not a dense range of scene IDs: previously excluded slots stay excluded.

**Hold B at the user's requested destination.** Of the 636 positions with a confirmed first placement, always waiting and always retrying both finish strictly in 313. They are not interchangeable. Retrying instead of waiting repairs **133** wrong placements and loses **133** correct ones. On another **180** correct placements, both choices pass strictly, but none of those retry completions has the full transport witness. The first decision and the physical realization of a retry are different events.

| Endpoint | A at tick 280 | Wait only | Retry only | Either | Neither |
|---|---|---:|---:|---:|---:|
| Strict | Correct (318) | 133 | 0 | 180 | 5 |
| Strict | Wrong (318) | 0 | 133 | 0 | 185 |
| Strict | Unconfirmed (4) | 2 | 1 | 0 | 1 |
| Low impact | Correct (318) | 130 | 0 | 180 | 8 |
| Low impact | Wrong (318) | 0 | 133 | 0 | 185 |
| Low impact | Unconfirmed (4) | 2 | 1 | 0 | 1 |
| Transport witnessed | Correct (318) | 313 | 0 | 0 | 5 |
| Transport witnessed | Wrong (318) | 0 | 129 | 0 | 189 |
| Transport witnessed | Unconfirmed (4) | 2 | 1 | 0 | 1 |

**Keep the four unconfirmed positions in the overall denominator.** Across all 640, strict totals are 315 for wait and 314 for retry. A strict finish requires the joint goal without monitored finger contact over the final ten samples; the action witness also checks transport and exclusive support. Low impact checks target release and collateral effects independently. It need not contain every strict finish.

| Paired contrast (320 each) | Endpoint | Unresolved | No route on at least one side | Other feasible | Must switch |
|---|---|---:|---:|---:|---:|
| Same instruction, two hand-backs | Strict / low impact | 4 | 185 | 74 | 57 |
| Same instruction, two hand-backs | Transport witnessed | 4 | 189 | 0 | 127 |
| Same observation, two instructions | Strict / low impact | 2 | 188 | 3 | 127 |
| Same observation, two instructions | Transport witnessed | 2 | 192 | 0 | 126 |

With the same instruction, only **57 of the 131** resolved pairs with a strict solution on both sides force the first choice to change. Requiring transport evidence changes both the eligible set and the count: **127 of 127**. Do not use the latter denominator for the former endpoint. Neither axis is a new set of executions. An unavailable option concerns these particular skills and this budget, not all policies. No participant was queried.

```sh
python -B -I -S experiments/shared/codex-319-rua-tabletop-controls/read319.py rest
```

## Matched pilot, not a participant score

Four resets cover four tables **but only one object pair**, a black bowl and a porcelain mug. Start each reset with each of two first deliveries. From the actual tick-280 hand-back, run the same 2 × 2 comparison: wait or attempt to move A to the other bin, then keep or reverse B's original destination. Each segment gets 280 ticks, even if idle. All 32 continuous episodes reached 840 ticks and all 26,880 ticks were independently replayed. An additional intent interpretation does not create another physical episode.

Fix B to its **requested** destination when comparing the first decision. This selects different arms under opposite instructions. The programmed retry is an attempt, not proof of a grasp.

| Outcome | First placement | Only wait works | Only retry works | Both work | Neither works |
|---|---|---:|---:|---:|---:|
| Strict | Correct | 8 | 0 | 0 | 0 |
| Strict | Wrong | 0 | 6 | 0 | 2 |
| Low impact | Correct | 8 | 0 | 0 | 0 |
| Low impact | Wrong | 0 | 6 | 0 | 2 |
| Transport witnessed | Correct | 8 | 0 | 0 | 0 |
| Transport witnessed | Wrong | 0 | 4 | 0 | 4 |

For the eight wrong placements, retrying and choosing B as requested met the A condition at tick 560 in all eight. All eight reached a ten-tick joint confirmation at some point, but two lost the goal by tick 840. Six retained the final strict outcome, only four had the complete transport and exclusive support evidence. A predicate alone does not tell us how the object got there.

For the same instruction across two initial deliveries, **6/8 pairs** require waiting when correct and retrying when wrong to pass both strictly. With transport evidence required, **4/8** do. The other pairs have at least one start where neither available option works. For identical observations across the two instructions, the counts are also 6/8 and 4/8; these are two views of the same data, not 16 independent pairs. This is a property of the available skills and budget, not an estimate of whether a particular agent uses feedback.

```sh
python -B -I -S experiments/shared/codex-319-rua-tabletop-controls/read319.py pilot
```

The reader checks the original [267 controls](../codex-267-atlas-tabletop-witness/README.md), screened directions, image receipts, pre-intervention equality and [293 endpoint definitions](../codex-293-rua-split-repair/README.md). It then independently recounts each goal from the tick masks. It does not regenerate private commands or raw images. This command checks the four pilot resets only. Neither command scores an online participant.
