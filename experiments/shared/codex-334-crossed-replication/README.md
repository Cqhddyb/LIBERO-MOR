# When does a success repeat on a second work surface?

[Registered design](../2026-12-31-codex-334-crossed-replication.md) · [Counting rules](method.md) · [Score your own logs / 中文复算](RUN.md) · [RUA card](rua-card.json) · [Native card](native-card.json)

**Two live interfaces of the same 8B model finished 279 and 277 of 584 positions.** But hold the instruction fixed and look at two different initial dispatches on two surfaces. The boolean interface passed at least once in **388** of 390 such comparisons and all four times in **none**. The named-skill interface passed at least once in just **292**, yet all four times in **83**. Neither demonstrated selective correction where it was necessary on both surfaces. More frequent replication of the endpoint is not enough to establish feedback use.

## Same instruction, two first dispatches, two surfaces

These are [closed live sessions](../codex-311-rua-live-interface-pairs/README.md), **not** the ongoing transfer panel. The agent receives the instruction and current RGB views. It chooses a continuation for A, then a destination for B. A fixed geometry controller executes each command. The boolean interface always waited on the first decision; the named interface always requested a retry. Each had one second-decision tie, counted in 584. The effect of wording is not isolated from other interface and lifecycle changes.

| RUA readout | Boolean | Named skill |
|---|---:|---:|
| Strict, unique positions | 279/584 | 277/584 |
| Strict after both dispatches at one start | 0/292 | 63/292 |
| At least one strict finish across four cells | 388/390 | 292/390 |
| Exactly two strict finishes, same dispatch on both surfaces | 364/390 | 191/390 |
| All four strict | 0/390 | 83/390 |
| All four low impact | 0/390 | 80/390 |
| All four with transport and support | 0/390 | 0/390 |

**Require evidence of a necessary switch.** For 47 of these comparisons the [independent controls](../codex-313-rua-required-switch/README.md) require waiting on a confirmed correct placement and retrying on a confirmed misdelivery on **each** surface, holding B's requested destination fixed. Both interfaces chose all four second routes correctly on 47/47. Neither made all required first choices on any of the 47. With the transport and exclusive-support criterion, this becomes 0/130 for both; for low impact, 0/47. Different endpoints define different opportunities. A rectangle with one necessary row is not a two-row opportunity.

**Denominators.** The 390 comparisons reuse 580 distinct positions from 146 registered resets. Four positions have no partner surface and remain in the original denominator. An individual position appears in at most three comparisons. Weighting each of 41 contributing object pairs equally gives a named-minus-boolean difference in all-four strict of +19.92 percentage points [12.80, 27.24], not the raw 83/390. The 10,000 clustered draws describe sensitivity to the observed pairs, not 390 independent experiments or the general ability of the model.

## What happened in the 83 four-way successes?

[Trace counts](trace.json) · [Rebuild from the checkout](trace334.py) · [Original named interface](../codex-309-rua-named-skills/README.md)

**The supervisor said retry in both situations. What differed was whether the low-level skill actually moved A.** The 83 successful comparisons reuse 63 distinct resets on 18 ordered object pairs. Remove that overlap before looking at the 126 executions. For each execution, compare retry to the separately measured 280-tick wait with the same prefix and the **actual** second destination. Both paths receive the same simulated time.

| State of A at the first hand-back | Unique executions | Requested retry | Confirmed retry grasp / lift / carry | A's requested predicate true throughout the retry window | Strict after wait / retry | Witnessed after retry |
|---|---:|---:|---:|---:|---:|---:|
| Already correct | 63 | 63 | 0 / 0 / 0 | 63 | 63 / 63 | 0 |
| In the wrong bin | 63 | 63 | 63 / 63 / 63 | 0 | 0 / 63 | 63 |

All 83 comparisons have **both patterns on both surfaces**. On correct first placements there was no three-tick bilateral grasp of A during the retry. A's requested predicate stayed true on ticks 281–560 and passed the final checks at 560 and 840. This is not proof of zero contact or displacement. On the wrong placements the same command to retry led to a documented transport and a witnessed finish, while waiting failed. Preserve all strict successes. Do not credit the supervisor with deciding when to intervene.

**Selection matters.** This subset was selected because all four endpoints passed. Over the entire panel, retries are not uniformly harmless. Among 291 already correct placements, one second answer tied. Relative to waiting with the same chosen second destination, the 290 complete paths gained 1 and lost 116 strict finishes. Among the 291 wrong placements, the corresponding counts are 113 and 0, including one incorrect second destination. The two unresolved cases passed neither path. The two groups are different requests on shared prefixes, not independent replications. Neither the subset nor the paired comparison tells us what a different learned skill would do.

The 47 strict comparisons where both surfaces **require** a switch involve only 7 ordered object pairs, 22 resets and 82 unique positions. The 130 witnessed comparisons involve 25 pairs, 85 resets and 208 positions. These are different opportunities from simply passing both dispatches. The necessary-switch test fixes the **requested** second destination, not the actual one used in the trace table.

```sh
python -B -I -S experiments/shared/codex-334-crossed-replication/trace334.py --verify
```

This retrospective check needs the source checkout, not just the 10-file outcome kit. It verifies measured live records and the four historical control paths per first dispatch, not new simulation. Expected report digest: `a97045634c87e94d976882c81e3e2502e7222efdc417222e9ec52a803c7301ab`.

## Same receiver, two requested objects, two surfaces

This separate panel uses the [profile-matched 298 subset](../codex-298-atlas-partner-triangle/README.md) of the [278 records](../codex-278-atlas-outcome-coverage/README.md). Here the **words change** between columns, not the initial dispatch. Do not pool these outcomes with RUA.

| Native readout | TBD-VLA | MolmoAct2 |
|---|---:|---:|
| Strict, unique positions | 58/612 | 146/612 |
| Strict in both directions at one start | 2/306 | 11/306 |
| At least one strict finish across four cells | 65/271 | 150/271 |
| Exactly two strict finishes, same requested object on both surfaces | 9/271 | 39/271 |
| Exactly two, both objects on one surface | 0/271 | 4/271 |
| Exactly two, one on each diagonal | 1/271 | 2/271 |
| All four reached strict at some point | 0/271 | 4/271 |
| All four strict at the end | 0/271 | 2/271 |
| All four low impact | 0/271 | 3/271 |
| All four first pass | 0/271 | 0/271 |

For MolmoAct2, **39 of 45** comparisons with exactly two strict passes repeated the same requested object rather than solving both directions. This is an observable asymmetry, not evidence that the model ignored a word. Layouts and object difficulty can differ. Two of the four comparisons where all cells reached strict lost at least one by the end. Low impact is a separate endpoint, not necessarily a superset of strict. A confirmed regrasp accompanied 21/612 and 30/612 low-impact finishes respectively, counted over all requests. It is not a causal repair estimate.

There are 153 starts, 570 distinct positions in rectangles and 42 without another surface on the same task. The all-four strict difference under equal object-pair weighting is only +0.61 points [0.00, 1.83] over 41 pairs. This is a floor check, not a ranking. The shape counts are more informative here.

## Verify from the checkout

```sh
D=experiments/shared/codex-334-crossed-replication
python -B -I -S "$D/export334.py" --verify
python -B -I -S "$D/audit334.py"
python -B -I -S "$D/kit334.py" Crossed-334.zip
```

The [export](export334.py) checks the source roster, original projected receipts and admissions, both live audits and physical controls, archived margins and independent recount. It does not rerun physics. The [second reader](audit334.py) counts all row pairs directly without using the grouping implementation. The 10-file offline kit is 147,944 bytes, SHA-256 `d0ca7b2492afa09f53addffc2dde873afaa7d03802da91ad07f2d43d43634b37`. Verify it independently, extract and follow `RUN.md`. These are descriptive, retrospective analyses, not new trials or tests of training exclusion.
