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
* Optional physical evaluation requires an independent evaluator and **both** sources at each matched start. Precommit the [crossover plan](../../../scripts/vla_diag_rua_crossover.py) using `freeze forks --starts forks/starts.json` before execution. Supply the resulting pin with `--paired-pin` and `--forks forks` on `score` only, after verifying `plan.json`, `starts.json` and all `branches.json` independently. Each motion must refer to exactly one physical prefix. The evaluator is responsible for binding the correct instruction and cameras to that prefix; hashes alone cannot authenticate a simulator.
* `conditional` compares the resulting choices with HOLD over the same 280 additional ticks. `by_start` keeps the two histories together, in source A/B order. A policy with any unresolved real decision has no conditional total. Missing a branch blocks the join. This is **not** online Hybrid performance, a deployment latency measurement, or evidence for an architectural cause.

The adapter and examples require no private service. The historical parity check uses the [previously selected panel](../codex-235-rua-tool-order-balance/README.md) with labels removed (NumPy and Pillow required). It does not infer new answers or establish representative performance.
