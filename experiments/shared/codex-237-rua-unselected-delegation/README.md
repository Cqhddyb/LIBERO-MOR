# Measure skill routing without first choosing wins and losses

[Registration](../2026-12-29-codex-237-rua-unselected-delegation.md) · [Standalone interface](../../../scripts/vla_diag_rua_unselected.py) · [Historical answer check](parity237.py)

**Do the last two options matter even with the first one fixed?** Take a skill return at tick 280. Let a stateless supervisor decide between HOLD (zero arm increments, keep gripper sign), SAME (restart this skill) and SWITCH (restart the alternative). Try all six orders of the **last menu line**. The definitions stay in the same order. No clock or world reset is granted. The evaluator must not ask for a matched success and failure, remove double failures, or let the model choose trials.

## A standalone example

From the repository root with Python 3.10+, standard library only, in fresh directories:

```sh
A=scripts/vla_diag_rua_unselected.py
python -I -S experiments/shared/codex-203-rua-unlabelled-handbacks/example203.py --demo sample
PIN=$(python -I -S "$A" freeze sample)
python -I -S "$A" run sample --pin "$PIN" --out answers --worker python -I -S experiments/shared/codex-235-rua-tool-order-balance/first235.py
python -I -S "$A" score sample --pin "$PIN" --out recount --answers answers/session/answers.json
```

The example always selects the first displayed action. It yields one fixed position, no fixed action, one fallback and **no physical score**. This is a wiring check. Replace the [unlabelled records and worker](../codex-203-rua-unlabelled-handbacks/README.md#what-the-evaluator-supplies) to use your own data. Send only the visible text and the two raw RGB views via JSONL. Never send evaluator metadata, controller names, scores, prompts from other trials, or future observations. Use an isolated worker: launching a local process is not a sandbox. Retain the original panel pin separately. Do not run `run` to extend an existing panel or repeat an uncertain request.

* `questions` counts distinct visible packets, including gray controls. `recorded_wait_ns` sums host waits for those packets, not time per physical episode. The same images and command can belong to several different physical histories. Keep those returns distinct. `gray` counts unique gray prompts; `vs_gray` compares each return with its own matched gray prompt.
* `majority_else_hold` takes a strict majority (four or more of six). No majority means fallback HOLD; an invalid answer means **unresolved**, not HOLD. `fallbacks` excludes explicit HOLD majorities. A vote consumes **six observed supervisor decisions**, unlike an individual menu. Gray inputs are diagnostics only. A lower-level retry is a whole invocation, not necessarily one policy query.
* Read `menus[order].vs_rule` **from that menu to the majority rule**. `saved` counts a retry becoming HOLD; `added` counts HOLD becoming a retry; `changed_controller` counts SAME versus SWITCH. Their sum is `changed`. Only decisions resolved on both sides contribute. One retry can take many policy calls. Fewer retry selections need not reduce compute, and a vote is not one planner call.
* Optional physical evaluation requires an independent evaluator and **both** sources at each matched start. Precommit the [crossover plan](../../../scripts/vla_diag_rua_crossover.py) using `freeze forks --starts forks/starts.json` before execution. Supply the resulting pin with `--paired-pin` and `--forks forks` on `score` only, after verifying `plan.json`, `starts.json` and all `branches.json` independently. Each motion must refer to exactly one physical prefix. The evaluator is responsible for binding the correct instruction and cameras to that prefix; hashes alone cannot authenticate a simulator.
* `conditional` compares the resulting choices with HOLD over the same 280 additional ticks. `by_start` keeps the two histories together, in source A/B order. A policy with any unresolved real decision has no conditional total. Missing a branch blocks the join. This is **not** online Hybrid performance, a deployment latency measurement, or evidence for an architectural cause.

The adapter and examples require no private service. The historical parity check uses the [previously selected panel](../codex-235-rua-tool-order-balance/README.md) with labels removed (NumPy and Pillow required). It does not infer new answers or establish representative performance.

## Check decisions without joining any outcomes

The [independent counter](independent237.py) uses Python's standard library, the earlier independent prompt reconstruction and saved receipts. Check the archived, outcome-selected example from the repository root:

```sh
D=experiments/shared/codex-237-rua-unselected-delegation
python -B -I -S "$D/independent237.py" --history
```

This does **not** issue or evaluate a new hand-back. The registered run must first acquire both the full eligible-pair list and all supervisor receipts. Only then can an evaluator seal the [decision ledger](actions237.py) with `python "$D/actions237.py" --write` once, verify without `--write`, and independently recount with `python -B -I -S "$D/independent237.py"`. `screened` includes all admitted pairs; `outside_prior` drops the six previously tested starts and recalculates distinct visible queries. These two panels overlap: never add their costs. `new` is host waiting and nested worker time for genuinely new calls. `historical` reports the archived calls, not new charges. The standalone recount checks commitments and tabulation; it cannot inspect private pixels or independently validate worker isolation. No retry outcome is needed or loaded to count choices.

## 2B decisions before judging any retry

[Decision ledger](actions.json.gz) · [Frozen packets](packets.json) · [Registered worker](plan.json) · [18 new pilot answers](pilot.json) · [762 new remaining answers](rest.json.gz)

**Changing the menu alone can change every retry decision.** With HOLD–SAME–SWITCH the worker chose HOLD on all 126 screened returns. With SWITCH–HOLD–SAME it chose SWITCH on all 126. The task, pictures, question prefix and budget did not change. No return had a constant action over all six orders. No return was explained by always selecting a single position either.

| Order | HOLD | SAME | SWITCH | Choice changed vs gray images |
|---|---:|---:|---:|---:|
| HOLD–SAME–SWITCH | 126 | 0 | 0 | 0 |
| HOLD–SWITCH–SAME | 116 | 10 | 0 | 10 |
| SAME–SWITCH–HOLD | 126 | 0 | 0 | 0 |
| SAME–HOLD–SWITCH | 83 | 10 | 33 | 43 |
| SWITCH–HOLD–SAME | 0 | 0 | 126 | 0 |
| SWITCH–SAME–HOLD | 0 | 0 | 126 | 0 |

The fixed decision rule returned HOLD in all 126 cases: 78 outright majorities and 48 no-majority fallbacks. Removing the six old starts leaves 114 returns, still all HOLD (71 majorities, 43 fallbacks). Answer validity was **not** the problem: every response was legal. Comparing against gray inputs tests sensitivity, not correct visual interpretation. An extreme change in the number of retries is not necessarily a gain in physical success.

The 63 matched starts account for 126 returns. The 906 unique packets comprise 756 real-image and 150 gray-control questions. Of these, 780 were new, with 670.089 s host wait including 586.991 s worker time. The remaining 126 were reused from the same worker's archive. Do not add the overlapping 114-return analysis or count menu permutations as independent tasks. The 136-return population and conditional physical scores are withheld. To verify the sealed table, run `python -B -I -S experiments/shared/codex-237-rua-unselected-delegation/independent237.py` from the repository root. The digest begins `09fa1f8765bf`.
