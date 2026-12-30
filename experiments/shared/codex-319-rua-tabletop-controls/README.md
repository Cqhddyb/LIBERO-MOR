# Does the supervisor need to change its decision?

[Registration](../2026-12-31-codex-319-rua-tabletop-controls.md) · [Return images](../codex-318-rua-tabletop-frames/README.md) · [Receipts](pilot.json.gz) · [Counts](pilot-card.json) · [Independent reader](read319.py) · [Host](run319.py)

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

The reader checks the original [267 controls](../codex-267-atlas-tabletop-witness/README.md), screened directions, image receipts, pre-intervention equality and [293 endpoint definitions](../codex-293-rua-split-repair/README.md). It then independently recounts each goal from the tick masks. It does not regenerate private commands or raw images. The other 160 resets and online participant results are not included.
