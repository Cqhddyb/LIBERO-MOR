# RUA | Did the agent use its practice history?

Qwen3-VL-2B-Instruct, CPU BF16. Two packages, two possible allocations. The user can keep the order or swap the destinations after pickup.

## Practice on one layout

First attempt: **2/4**. After one retry per failure: **2/4**. The agent repeated the prior answer on 2/2 retries. Both notes retain failed attempts. Practice cost: 6 model calls, 21 output tokens, 3,360 equivalent control steps (budget 4,480).

## Frozen notes on four other layouts

| History | Keep | Swap | Swap to basket | Swap to plate | Both updates right | Changed routes vs no note | Correct & DONE | False DONE / wrong |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| No note (reused) | 8/8 | 0/8 | 0/4 | 0/4 | 0/8 | 0/16 | 8/16 | 8/8 |
| Same original order | 8/8 | 3/8 | 3/4 | 0/4 | 3/8 | 3/16 | 11/16 | 5/5 |
| Opposite original order | 8/8 | 0/8 | 0/4 | 0/4 | 0/8 | 0/16 | 8/16 | 8/8 |
| Same order, results masked | 8/8 | 0/8 | 0/4 | 0/4 | 0/8 | 0/16 | 8/16 | 8/8 |

Direction refers to the pudding; the cheese goes to the other receiver. Each original order gets the same note on KEEP and SWAP. The opposite-order arm is not prerequisite-task transfer.

Masking only PASS/FAIL changed **3/16 routes** (0 gains, 3 losses) and **0/16 declarations**. Attempt counts remain visible. A change confined to one direction is not evidence of a general swap rule.

All 96 new requests bind the note, prompt and actual image pair. This establishes delivery, not causal use. The [previous five conditions](experience_card.md) and the three added here contain **128 distinct exam cells**, 256 model calls and 713 output tokens in total. The no-note row is counted once.

These are replay decisions on 8 verified exam paths and 2 separate practice paths, not new physical runs, independent tasks or an official ASPIRE evaluation. Keep [online results](rua_card.md) separate. [Evidence and pins](practice_card.json) · [Protocol](RUA.md).

Recount: `python scripts/vla_diag_atlas_practice_card.py --check`.
