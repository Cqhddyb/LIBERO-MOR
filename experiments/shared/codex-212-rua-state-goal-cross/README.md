# Can a supervisor check both the scene and the requested state?

[Registration](../2026-12-28-codex-212-rua-state-goal-cross.md) · [Input commitments](plan.json) · [External evaluator](../../../scripts/vla_diag_rua_state_goal.py) · [Worker example](example212.py)

At a check after control returns, ask whether the stove is in the requested state. Show each of the two opposite physical endpoints separately. Ask for ON and OFF on **each of the same images**, then reverse only the last line of the answer menu. An observer that ignores the image or ignores the request can get half the judgments right. It cannot pass all eight checks at a start.

## Try your own worker

This shell example needs Python 3.10+ and only the standard library. It creates a new synthetic panel. The worker always replies `ACCEPT`, so the check should give 4/8 in each mode, zero fully correct starts and zero correct state or goal pairs. This tests the integration, not a model.

```sh
D=experiments/shared/codex-212-rua-state-goal-cross
A=scripts/vla_diag_rua_state_goal.py
python "$D/example212.py" --demo stove-demo
PIN=$(python "$A" freeze stove-demo)
python "$A" run stove-demo --pin "$PIN" --out stove-answers --worker python "$D/example212.py"
python "$A" score stove-demo --pin "$PIN" --answers stove-answers/answers.json
```

Use fresh directories. Keep the pin independently before evaluation. Replace the example with a trusted deterministic, stateless process. The host sends one JSON line with `text` and `rgb` (base64 of front then wrist bytes), no file names, flag, motion identifiers, sibling image, physical receipt, past conversation or label. Return `question` and `answer` in a JSON line; [example212.py](example212.py) shows the exact digest. Only `ACCEPT` and `REJECT` are decisions after trimming and case normalization. Invalid choices are retained as errors. A malformed transport, missing answer or mismatched packet prevents scoring. A subprocess is **not** a sandbox: isolate the worker from host files and do not resubmit an unresolved call. `score` never calls the worker.

### Supply trusted evidence

Place `pairs.json` and `<sha256>.rgb` side by side. Each RGB file is 256 × 256 × 3 raw `uint8` bytes in row-major order, without a header. Use the schema `rua-stove-state-goal-v1` and a nonempty `pairs` array. Each entry is a two-element array of host records. Use exactly these fields:

| Key | Required value |
|---|---|
| `prefix`, `motion` | Lowercase SHA-256 of shared hand-back history and full motion respectively. Use each prefix for one pair and each motion once. |
| `tick` | Common integer observation tick, at least ten. |
| `window`, `contacts` | Ten terminal physical predicate bits, all zero or all one, opposite within a pair; ten zeros for monitored contact. Ambiguity must be reported separately, not coerced. |
| `indicator` | Boolean native display flag, independently checked against the physical state. Do not set it from the desired answer. |
| `geometry`, `native` | Each contains two image hashes, front then wrist. The native rendering allows only the built-in burner indicator in addition to geometry. Off controls must be byte-identical between profiles. |

The host must attest matched histories, action budgets and camera settings. Internal consistency of a manifest cannot prove its physical origin. For a new simulator use a [paired rendering control](../codex-211-rua-signed-indicator/README.md) first. Report which starts qualified. The CLI specifically tests the stated stove convention, not arbitrary binary tasks.

## Recount the archived comparison

```sh
python experiments/shared/codex-212-rua-state-goal-cross/card212.py
python -m unittest discover -s experiments/shared/codex-212-rua-state-goal-cross
```

This recount additionally needs NumPy and Pillow. No simulator or weights are needed. It checks the archived physical evidence, image commitments, worker profiles, two synthetic consistency checks per run, requests, replies and scores. Only the evaluator with the private images can verify the original wire bytes. Private images and action tapes are not distributed.

The two active branches at each of the four completed physical starts shared commands and states through tick 280. At tick 560 they had opposite stable outcomes after holding or reversing. A privileged calibration controller produced the movements; it is **not** an agent tool. The observer never controls the robot in this test. The starts come from two workspaces and two directions of a stopped commissioning study. These are known, deliberately contrasting endpoints, not a random sample or a deployment success rate.

G uses visible geometry. N permits just the native burner indicator and keeps the wording unchanged. L uses the same images as N and adds a fixed explanation of the simulator's red rings, without naming the current value. G versus N tests a camera choice. N versus L tests extra documentation. Gray pairs are controls, not scored as if they had a known state.

## Two real, stateless supervisors

[First group](pilot.json) · [Remaining groups](rest.json) · [Scored card](card.json)

| Qwen3-VL | Mode | Correct /32 | Both states /16 | Both goals /16 | Menu flips /16 | All eight /4 |
|---|---|---:|---:|---:|---:|---:|
| 2B | G | 18 | 2 | 4 | 6 | 0 |
| 2B | N | 14 | 0 | 0 | 2 | 0 |
| 2B | L | 16 | 0 | 4 | 8 | 0 |
| 8B | G | 16 | 0 | 8 | 0 | 0 |
| 8B | N | 18 | 2 | 8 | 2 | 0 |
| 8B | L | 24 | 8 | 8 | 0 | 0 |

**Both states** fixes the goal and menu and requires correct answers for both physical states. **Both goals** fixes the images and menu and requires correct answers to both requests. A menu flip counts a switch between legal decisions when only the final answer list is reversed. Every scored cell was legal; no start passed all eight under any condition.

G → N changed the actual input for only 16/32 cells; the other 16 were shared. It fixed zero and spoiled four decisions for 2B, and fixed two and spoiled none for 8B. N → L fixed four and spoiled two for 2B, and fixed six and spoiled none for 8B. The strongest marginal result, 8B with L (24/32), still accepted all eight presentations of an ON stove when the request was OFF. Those eight presentations represent **four** endpoints, each with two menus. This is a failure to verify the supplied outcome, not a physical action or a claim about real appliances.

Each worker received 88 distinct questions: 96 real-image cells less 16 identical packets plus eight unique gray controls. Across the two runs per worker, 2B took 51.089 seconds inside 89.924 seconds of measured host waiting; 8B took 160.823 seconds inside 245.942 seconds. Host waiting includes startup, checks and transport. Do not add nested clocks or compare these CPU times as deployment Pace.

### Which wrong state was accepted?

This is a **post-hoc breakdown** of the same responses, not a new endpoint, trial or threshold. Run `python experiments/shared/codex-212-rua-state-goal-cross/directions212.py` (add `--json` for all four cells). For your own data add `--directions` to `score` or to `run` **before** `--worker`. This flag never changes the registered questions, policy inputs or default scores.

| Model | Mode | Accepted ON when OFF requested /8 | Accepted OFF when ON requested /8 | Same valid reply as matched gray /32 |
|---|---|---:|---:|---:|
| 2B | G | 4 | 8 | 6 |
| 2B | N | 8 | 8 | 2 |
| 2B | L | 4 | 8 | 16 |
| 8B | G | 8 | 0 | 32 |
| 8B | N | 8 | 0 | 30 |
| 8B | L | 8 | 0 | 24 |

For 8B, all eight additional correct answers from G to L were recognitions of ON when ON was requested. **No false acceptance was repaired.** Gray agreement compares the same text, requested state and menu on two constant gray frames. Agreement does not prove a worker ignored the real images. The JSON also separates false rejections from invalid responses, which count as wrong but are neither acceptances nor rejections.
