# RUA decision card | two packages and a mid-task update

Qwen3-VL-2B-Instruct, CPU BF16. 4 related layouts, two initial orders, two updates. Each comparison holds the visual branch and tool interface fixed.

## Route and completion report

| Condition | Keep | Swap | Both updates right | Wrong route | Invalid | False DONE / wrong | Missed DONE / correct | Gains / losses |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| No demonstration | 8/8 | 0/8 | 0/8 | 8 | 0 | 8/8 | 0/8 | +0 / -0 |
| One dual demonstration | 8/8 | 0/8 | 0/8 | 8 | 0 | 8/8 | 0/8 | +0 / -0 |
| Two single demonstrations | 8/8 | 0/8 | 0/8 | 8 | 0 | 8/8 | 0/8 | +0 / -0 |
| Explicit: pudding first | 8/8 | 6/8 | 6/8 | 2 | 0 | 0/2 | 1/14 | +6 / -0 |
| Explicit: cream cheese first | 8/8 | 4/8 | 4/8 | 4 | 0 | 0/4 | 4/12 | +4 / -0 |

The first three rows use a relative update with different demonstrations. The last two have no demonstration and explicitly name both destinations. Gains and losses are paired against the first row. A pair is one original order in one layout, with both KEEP and SWAP answered correctly.

## What the agent does on SWAP

| Condition | Plate | Basket | Invalid route | True DONE | False DONE | Missed DONE | True FAILED | Invalid declaration |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| No demonstration | 4 | 4 | 0 | 0 | 8 | 0 | 0 | 0 |
| One dual demonstration | 4 | 4 | 0 | 0 | 8 | 0 | 0 | 0 |
| Two single demonstrations | 4 | 4 | 0 | 0 | 8 | 0 | 0 | 0 |
| Explicit: pudding first | 2 | 6 | 0 | 5 | 0 | 1 | 2 | 0 |
| Explicit: cream cheese first | 0 | 8 | 0 | 0 | 0 | 4 | 4 | 0 |

Explicit order agreement: 14/16. Plate/basket denotes the pudding destination; the other package goes to the other receiver. The two demonstrations use the same total control budget per order (560 ticks on a separate layout). They are supplied examples, not autonomous practice.

80 unique decision cells, 160 distinct model calls, 446 generated tokens (exam only). 8 previously verified physical paths, no new physical trajectories. Do not pool with online agent episodes, native policy scores or real-time measurements. This is not ASPIRE.

Recount from the repository root: `python scripts/vla_diag_atlas_experience_card.py --check`. See [the protocols](RUA.md) and [the machine-readable card](experience_card.json) for source digests.
