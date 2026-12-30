# Two directions × two work surfaces

[Study log](../2026-12-31-codex-334-crossed-replication.md) · [Input construction](roster334.py) · [Offline reader](crossed334.py) · [Independent count](audit334.py) · [Synthetic tests](test_crossed334.py)

These artificial examples all pass two of four cells. They answer different questions. Each line is one work surface. The two columns are two requested objects (native) **or** two initial dispatches for an unchanged instruction (RUA).

| Four outcomes | What repeats? | What we cannot conclude |
|---|---|---|
| `11 / 00` | Both directions work on the first surface. | Neither direction worked on the other one. |
| `10 / 10` | One direction works on both surfaces. | Neither surface shows both directions. |
| `10 / 01` | Each surface and each direction shows a hit. | No direction works twice. |
| `11 / 11` | Both directions work on both surfaces. | Success alone does not show that feedback was necessary. |

**Design.** Use the [native plan](native-plan.json.gz) and [RUA plan](rua-plan.json.gz) separately. A two-direction row binds an ordered object pair, one work surface, one reset, a task key, two ordered text commitments and two distinct evaluator IDs. Compare every unordered pair of distinct surfaces for that task on those objects. First sort the two surface names lexicographically; the column order is fixed by the plan. Same names and text do not fix layouts, lighting, feasible actions or exact poses. Tasks seen on just one surface remain in the original rates. Missing data for a registered row invalidate the comparison.

- **Native**: use the [298 admission graph](../codex-298-atlas-partner-triangle/README.md), including both plate and non-plate rows. The task key is the actual receiver. A basket is not a wooden tray. Column 1 requests the first object and column 2 the second, with both prompt digests fixed across surfaces. The two agents share the measured reset and cameras within a start. This does not match post-action trajectories.
- **RUA**: use the [311 live transfer sessions](../codex-311-rua-live-interface-pairs/README.md). Fix the ordered object pair and the requested assignment. Columns are the forced first dispatches `ap-br` and `ar-bp`, **not** labels that a delivery succeeded. The same user intent is evaluated under each interface's own wording. The canonical question IDs are evaluator join keys. A valid physical return only transfers control; it does not mean the next action was appropriate.
- **Check feedback separately**: use the [313 rule](../codex-313-rua-required-switch/README.md) at each endpoint. With the second destination held as requested, one confirmed placement must allow success only by waiting and the wrong placement only by retrying. Both surfaces must qualify to count as a replicated opportunity. Unresolved cases do not qualify but stay in the original rates. No equivalent control was demonstrated for the native trials.

**Counting.** Original counts use each position once. For rectangles, a row can have multiple partners. We count both directions on a surface (two rows per rectangle), the same direction across surfaces (two columns per rectangle) and all four cells. These are not additional trials. For the all-four rate we also average rectangles within an ordered object pair before giving pairs equal weight. Sample those pairs jointly for the two participants, with replacement, 10,000 times (`Random(33420261231)` per endpoint). Use nearest-rank 95% limits, reported only for at least five contributing pairs. Objects recur across pairs. Intervals measure sensitivity within this design; constant samples do not establish equivalence or performance on new objects.

```sh
D=experiments/shared/codex-334-crossed-replication
python -B -I -S "$D/roster334.py" --verify
python -B -I -S "$D/test_crossed334.py"
```

Only the first command needs the surrounding checkout. The synthetic tests cover all 16 patterns, repeated rows, missing evidence, conditional switching, ties, zero opportunity, object-pair weighting and malformed inputs. Neither command runs a policy or simulator.
