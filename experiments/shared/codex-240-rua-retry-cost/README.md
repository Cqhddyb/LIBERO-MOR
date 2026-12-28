# What did the retry calls buy?

[Registration](../2026-12-29-codex-240-rua-retry-cost.md) · [Portable scorer](../../../scripts/vla_diag_rua_retry_cost.py) · [Independent dynamic program](independent240.py)

For each hand-back compare the selected continuation with HOLD **from the same physical state**. `rescued` and `lost` are opposite changes; `kept` and `neither` may still include calls. In `neither`, distinguish a missed rescue from a state where none of the three controls worked. This is retrospective accounting, not an online policy, real-time speedup or a new overall score.

## Recount both supervisors offline

From a trusted source checkout (Python 3.10+, NumPy and Pillow), build the [two-supervisor example](portable.md). The [builder](bundle240.py) checks the original action ledgers and measured continuations before writing a new file. It does not request any policies or run simulation.

```sh
D=experiments/shared/codex-240-rua-retry-cost
python -B "$D/bundle240.py" RUA-Retry-240.zip
python -B -m unittest discover -s "$D"
```

Check the archive against SHA-256 `b4c8cd469de109a6572f1aba526e08988b2dbf28d19649dac7bce3f3d7d13678` (352,483 bytes). **Inside the extracted directory** run `python -B -I -S verify240.py` with only the standard library. The [verifier](verify240.py) binds each card to the right supervisor and checks that the physical evidence and fixed rules agree before recomputing all 18 rows. The table prints strict results; both criteria are checked. This verifies summaries, not the original physical trajectory or private frames.

## Use a new supervisor

1. Register the physical forks as in [the crossover protocol](../codex-199-rua-crossover-retry/README.md#recount-or-supply-your-own-measured-branches). Keep the full `plan.json` and later `branches.json` with the **trusted evaluator**. Each measured state needs HOLD, the original learned skill and the alternative. No history, success flags, evaluator metadata or branch outcomes go to the planner.
2. Before joining outcomes, write `choices.json` as a map of menu name to a complete map of parent motion digest to `hold`, `same`, `switch` or `invalid`. Store the printed commitment separately. A single invalid decision withholds that entire menu. Missing hand-backs, duplicate JSON keys, altered plans and incomplete physical forks fail validation.
3. Run from a checkout or copy `vla_diag_rua_retry_cost.py` and `vla_diag_rua_crossover.py` into one directory. Use Python 3.10+ with the standard library. `independent240.py` can cross-check the resulting table using a different algorithm; it is **not** a substitute for the receipt and pin checks.

```sh
S=scripts/vla_diag_rua_retry_cost.py
python -B -I -S "$S" freeze MY_PANEL
# After the trial ledger and physical evidence have been verified, replace PIN:
python -B -I -S "$S" score MY_PANEL --pin PIN > MY_PANEL/expected.json
python -B -I -S experiments/shared/codex-240-rua-retry-cost/independent240.py MY_PANEL
```

### Two different hindsight questions

* **Preserve wins:** require success on every state the selected rule solved. Other states may also succeed. Sum the cheapest successful continuation on each required state. An unnecessary retry on a HOLD success contributes no minimum cost.
* **Match count:** require at least as many successes anywhere in the panel. Start with every free HOLD success. Each remaining state is worth at most one rescue; sort the lowest successful call count per rescuable state and sum the first *k* to buy *k* additional successes. `oracle_wins_at_spent_calls` is the largest count at or below the actual bill. Reallocating calls can change *which* requests succeed.

Both are **lower bounds on calls using known outcomes**, not savings a live supervisor can realize. They do not price the supervisor, camera, clock, memory, physics, concurrency or safety. The skills differ in inference cost. HOLD has zero lower-policy queries but consumes the same 280 remaining simulator ticks. Report the per-skill split. Never add the chosen calls to the already incurred cost of measuring all alternatives.

## Measured continuations, not live upper-level trials

The [original forks](../codex-199-rua-crossover-retry/README.md) cover 46 hand-backs from 23 paired requests at 22 starts. The two initial policies were selected for opposite outcomes, and one entire request is excluded. Do not extrapolate to naturally occurring states. The scores below are conditional on this same set of measured continuations. Both stricter support checks and the original strict checks give the same counts here.

### Qwen3-VL-2B-Instruct

[All six menus and fixed rules](2b.json). Query columns count the learned continuation only. “On rescues” includes every call on states switched from failure under HOLD to success. It does not imply every call was necessary. The two rightmost columns are hindsight minima, not deployable policies.

| Order or fixed rule | Strict / 46 | Gains / losses vs HOLD | Queries | On rescues | Preserve wins | Match count |
|---|---:|---:|---:|---:|---:|---:|
| Always HOLD | 22 | 0 / 0 | 0 | 0 | 0 | 0 |
| Always SAME | 20 | 2 / 4 | 1,196 | 48 | 48 | 0 |
| Always SWITCH | 27 | 6 / 1 | 1,196 | 164 | 156 | 128 |
| HOLD, SAME, SWITCH | 22 | 0 / 0 | 0 | 0 | 0 | 0 |
| HOLD, SWITCH, SAME | 22 | 0 / 0 | 244 | 0 | 0 | 0 |
| SAME, SWITCH, HOLD | 22 | 0 / 0 | 24 | 0 | 0 | 0 |
| SAME, HOLD, SWITCH | 23 | 2 / 1 | 564 | 56 | 52 | 24 |
| SWITCH, HOLD, SAME | 27 | 6 / 1 | 1,196 | 164 | 156 | 128 |
| SWITCH, SAME, HOLD | 27 | 6 / 1 | 1,196 | 164 | 156 | 128 |

With HOLD listed first, reversing the other two options added 216 queries on eight already successful states and 28 on one state that still failed. No physical success label changed. With SWITCH first the agent always switched. Of 1,196 queries, 164 occurred on six rescues, 24 on one regression, 536 on 21 states successful either way and 472 on 18 failures either way. All the measured rescues together could be retained with 156 queries if the outcomes were known. A different set of 27 successes would cost only 128. This does not demonstrate that a real agent could identify those states from its observations.

To regenerate a checked input set from the repository (NumPy and Pillow needed for the upstream checks), use `python -B experiments/shared/codex-240-rua-retry-cost/card240.py 2b --export NEW_DIR`. The portable `freeze` command above should then give `86263fb4c7f767e3f29b7e0f417f3bd22daef0042e70a87af5defede7f37a501`. Use `score` without redirecting over the exported `expected.json`.

### Qwen3-VL-8B-Instruct

[All orders and fixed rules](8b.json). Same 46 hand-backs and same physical outcomes as above. The reference is always HOLD in this table, **not** the neighboring menu. The three fixed rules are unchanged.

| Order | Strict / 46 | Gains / losses vs HOLD | Queries | On rescues | Preserve wins | Match count |
|---|---:|---:|---:|---:|---:|---:|
| HOLD, SAME, SWITCH | 23 | 3 / 2 | 604 | 84 | 76 | 24 |
| HOLD, SWITCH, SAME | 25 | 3 / 0 | 536 | 84 | 76 | 72 |
| SAME, SWITCH, HOLD | 24 | 3 / 1 | 504 | 84 | 76 | 48 |
| SAME, HOLD, SWITCH | 23 | 2 / 1 | 416 | 56 | 48 | 24 |
| SWITCH, HOLD, SAME | 25 | 4 / 1 | 724 | 112 | 104 | 72 |
| SWITCH, SAME, HOLD | 24 | 3 / 1 | 664 | 84 | 76 | 48 |

Two menus each produce 25 successes but have different effects. HOLD, SWITCH, SAME requests 20 retries (536 queries): three rescues, no losses. SWITCH, HOLD, SAME requests 27 retries (724 queries): four rescues and one loss. Even the hindsight cost of preserving the exact successes differs (76 vs 104 queries). Matching the **count alone** costs at least 72 queries in both cases. This illustrates why a report should give both outcomes and resource use, not why an operator should choose either menu after seeing this table.

For all the ordering contrasts, worker provenance and limitations, see the [six-order panel](../codex-235-rua-tool-order-balance/README.md). The 8B source check is `python -B experiments/shared/codex-240-rua-retry-cost/card240.py 8b --export NEW_DIR`. The portable input pin is `b652036ac87e9231c097ee1f99eb8bbd2ebac83da7d3d46e96fb3877d7e7e52d`.
