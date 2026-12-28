# Does another skill call actually help?

From this extracted directory, with Python 3.10+:

```sh
python -B -I -S verify240.py
```

No installation, model, simulator, network or other repository files are needed. Check the archive digest against a trusted copy first: the inventory catches accidental changes, not a malicious replacement of both data and code. This is a recount of published summaries, not a replay from private commands, images or model weights.

Each line compares one rule or tool order against HOLD on the **same 46 hand-backs** (23 deliberately discordant paired requests, 22 distinct starts). An excluded pair is not a failure. The two supervisors are Qwen3-VL-2B-Instruct and Qwen3-VL-8B-Instruct. Only the final tool listing varies within a supervisor. Fixed rules use no supervisor decisions. The six orderings are repeated measurements of the same states, not extra independent trials. Do not pick the best ordering as an overall score.

* `strict/46`: predicate true and no monitored finger contact over the ten final ticks. `rescued` and `lost` count changes from HOLD, not from the time of the hand-back.
* `retries` counts delegations. `queries` counts their lower-level inference calls. `on_rescues` is the part spent on rescued states, not a minimum cost. All branches use 280 remaining simulation ticks, including HOLD. These numbers neither price the supervisor nor measure wall time.
* `preserve_wins` is the hindsight minimum number of queries to retain those particular successes. `match_count` lets successes move between states. Both know outcomes unavailable at decision time.

Each model directory holds its immutable card, a roster, six decision maps, terminal evidence for three actions per state and a complete expected report including the direct-support criterion. The checker reruns the scoring CLI and a separate dynamic program. For a new policy, place `plan.json` and `choices.json` in a **separate** directory and freeze the decision map before adding `branches.json` from an independent evaluator. Never modify the examples or copy their physical outcomes onto new states.

```sh
python -I -S vla_diag_rua_retry_cost.py freeze my-panel
python -I -S vla_diag_rua_retry_cost.py score my-panel --pin PIN_FROM_FREEZE
```
