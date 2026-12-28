# What did the retry calls buy?

[Registration](../2026-12-29-codex-240-rua-retry-cost.md) · [Portable scorer](../../../scripts/vla_diag_rua_retry_cost.py) · [Independent dynamic program](independent240.py)

For each hand-back compare the selected continuation with HOLD **from the same physical state**. `rescued` and `lost` are opposite changes; `kept` and `neither` may still include calls. In `neither`, distinguish a missed rescue from a state where none of the three controls worked. This is retrospective accounting, not an online policy, real-time speedup or a new overall score.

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
