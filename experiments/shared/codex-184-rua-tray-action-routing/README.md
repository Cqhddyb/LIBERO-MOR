# Who supplies the conditional logic?

[Registration](../2026-12-28-codex-184-rua-tray-action-routing.md) · [Input decisions](../codex-181-rua-tray-held-object/README.md) · [Earlier rule](../codex-170-rua-name-to-action/rule170.py) · [Tray scoring](rule184.py) · [Full card](card.json)

A planner that names the held object and a tool that compares its name to a request form a **different system** from a planner that decides what to do. Here both systems can be evaluated on the same 28 supplied transfer holds, using the same recorded answers. No model was called and no robot moved. We chose this follow-up after seeing the earlier marginal results.

## What failed when the names were right?

We restrict each worker separately to cases where it named the package correctly with both label orders. On those same holds, the original worker still had to open for one request and retain for the other. Both action prompts were asked in two menu orders.

| Worker | Stable correct holds | Correct when it should place | Correct when it should keep | All four action answers right |
|---|---:|---:|---:|---:|
| 2B | 27/28 | 40/54 | 7/54 | 0/27 |
| 8B | 19/28 | 3/38 | 27/38 | 0/19 |

The remaining holds had conflicting naming answers, not two wrong names or invalid responses. The two rows condition on different subsets. Do not infer that one worker is generally better at recovery. The result distinguishes **reported recognition** from the behavior required by this particular conditional instruction.

## What if a tool supplies the rule?

The host compares the predicted name with the package specified by the user. A match selects direct opening. A mismatch selects a delegated closed retreat. The host does not receive the true object when routing. The separate [physical table](../codex-180-rua-tray-opposite-intents/README.md) determines which choice would work. `Consensus` uses two naming calls per hold; it abstains on conflict. `First` and `second` each use one naming call in a fixed order. We retain **both orders**, not whichever won.

| Worker / decision source | Correct / scheduled | Answered | Same image, both requests | Both grasps, all orders and requests | Gray correct / answered¹ |
|---|---:|---:|---:|---:|---:|
| 2B original | 49/112 | 112/112 | 0/56 | 0/12 | 56/112 |
| 2B + consensus | 108/112 | 108/112 | 54/56 | 11/12 | 64/112 |
| 2B + first (pudding A) | 112/112 | 112/112 | 56/56 | 12/12 | 64/112 |
| 2B + second (cheese A) | 108/112 | 112/112 | 54/56 | 11/12 | 64/112 |
| 8B original | 48/112 | 112/112 | 0/56 | 0/12 | 56/112 |
| 8B + consensus | 76/112 | 76/112 | 38/56 | 5/12 | — / 0 |
| 8B + first (pudding A) | 112/112 | 112/112 | 56/56 | 12/12 | 64/112 |
| 8B + second (cheese A) | 76/112 | 112/112 | 38/56 | 5/12 | 48/112 |

¹ All gray rows have 112 scheduled positions, using only six fixed gray answers per worker. The 8B consensus rule abstained everywhere with gray inputs. Accuracy among answered positions is undefined there. Four holds lack matched partners but still count in the individual and same-image columns.

The apparently perfect first-order result comes from **28 naming decisions**, each projected onto four positions using an externally supplied rule. It is neither 112 independent findings nor 112 autonomous successes. Changing only the label order changes the result. Applying consensus to 2B gains 61 positions and loses two to abstention. For 8B it gains 46 and loses 18 to abstention. These are decision contrasts, not timing or safety improvements. Report host logic, number of calls, abstention and coverage separately from planner performance.

| Split | 2B original / consensus | 8B original / consensus | Positions per worker |
|---|---:|---:|---:|
| Kitchen development | 8 / 16 | 7 / 8 | 16 |
| Study development | 6 / 16 | 7 / 12 | 16 |
| Kitchen transfer | 25 / 52 | 25 / 28 | 56 |
| Study transfer | 24 / 56 | 23 / 48 | 56 |

## Recount or score a new transcript

From the repository root with Python 3.10+, NumPy and Pillow, using new output paths:

```sh
python experiments/shared/codex-184-rua-tray-action-routing/card184.py
python experiments/shared/codex-181-rua-tray-held-object/card181.py --export existing
python scripts/vla_diag_rua_held.py --tray decompose existing/2b.json routed-2b.json
python scripts/vla_diag_rua_held.py --tray decompose existing/8b.json routed-8b.json
```

For another worker, first [rebuild and verify the inputs](../codex-183-rua-tray-rebuild/README.md). Pass its verified `answers.json` to `--tray decompose`. The command accepts only this roster and a complete transcript. `INVALID` is an explicit abstention, not a missing question. The original main/living `decompose` command remains unchanged.
