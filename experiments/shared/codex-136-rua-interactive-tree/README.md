# Tree-40: take four decisions, not one multiple-choice test

[Registration](../2026-12-27-codex-136-rua-interactive-tree.md) · [CLI](../../../scripts/vla_diag_rua_tree.py) · [Example worker](worker136.py) · [Physical bank](../codex-135-rua-physical-action-tree/README.md)

Choose the package, respond to an updated destination, decide whether to take
control to open the gripper, then declare DONE or FAILED. Each decision takes
you to the corresponding **measured** next state. All valid action sequences
are covered; the judge always scores the **requested** goal. This is a replay
benchmark for deterministic, stateless planners, not a new live run or a test
of arbitrary code, actuator commands, hidden memory or deployment latency.

## 1. Check the published examples

From the repo root, with Python 3.10+, NumPy and Pillow (no simulator, images,
network, model or GPU):

```sh
CLI=scripts/vla_diag_rua_tree.py
D=experiments/shared/codex-136-rua-interactive-tree
python "$CLI" self-check
python "$D/card136.py"
python -m unittest discover -s "$D"
```

The first command reconstructs every selected trajectory of [the 8B agent](../codex-131-rua-living-hybrid/README.md)
from archived answers. It requires all 160 observations and choices, 110
distinct model inputs, 40 physical outcomes and declarations to match.
The second also checks [the three controls](controls.json) and [card](card.json).

## 2. Run an external planner

If the evaluator already has a validated RGB archive, start at `run`.
Otherwise [rebuild the 20 physical groups](../codex-135-rua-physical-action-tree/README.md#verify-without-running-simulation)
on a compatible simulator. `pack` checks all 80 receipts and all 320 pairs of
camera reads, including repeated frames, before creating a local archive of
135 unique pairs. Never give the archive, bank, agent history from another
request, or evaluator files to the model. Choose fresh output paths.

```sh
python "$CLI" pack "$BANK" tree40.zip
python "$CLI" run tree40.zip result --worker python -I -u "$D/worker136.py" opening
python "$CLI" score result/answers.json recounted.json
```

Replace the worker argv after `--worker` with your trusted program. Load its
weights once. Read one JSON line and flush one response at a time. Send only
stdout replies; diagnostics go to stderr. `--timeout` before `--worker` is a
transport guard (300 s by default), not a task budget. No shell is needed.
**A child process is not a sandbox.** Run untrusted agents separately, with
no access to the evaluator, identifiers, sibling trials, clock or network.

* Input: `text` (full prompt) and `rgb` (base64 of two consecutive HWC uint8
  256×256×3 frames, front then wrist). The text carries the instruction,
  updates so far, requested actions and measured gripper opening. A historical
  grant states that a command ended; it does not assert physical success.
* Output: `question` and `answer`. Compute `question` as the lowercase SHA-256
  hex digest of the concatenated **binary** SHA-256 digests of UTF-8 text,
  raw front bytes and raw wrist bytes, in that order. See `respond()` in the
  example. Use the prompt's vocabulary: `PUDDING` / `CHEESE`, `PLATE` /
  `BASKET`, `RETRY` / `RETRACT`, `DONE` / `FAILED`. Trim and uppercase before
  matching. An unrecognised short answer becomes `INVALID`; malformed packets,
  misbound answers and transport failures abort, not an incorrect robot action.
* The host only requests reachable inputs and reuses identical ones. The
  scorer regenerates this exact set and rejects missing, foreign or duplicate
  responses. Do not use input order, identifiers or memory across calls.
  A submitted transcript does not prove which model supplied the decisions.
* `card.json` separates verified strict per scheduled condition from physical
  rates conditional on reaching the terminal state. Invalid control stops the
  path; the physical result is unknown. Invalid declarations never erase an
  outcome. Report pair eligibility alongside paired reactions. `transport.json`
  logs host waits for distinct messages only. Do not infer online timing.

## 3. Why report both sides of a pair?

Results on the 32 transfer conditions (four layouts of **one** object graph).
The eight development conditions are separate. The controls use the explicit
order and correction, ignore all images, and always declare DONE. At hand-back
they either delegate unconditionally, open unconditionally, or open only
when the reported aperture is below 0.75. They are task-specific rules.

| Planner | Normal strict | Blocked strict | Retry despite empty fingers, normal | Appropriate on both / eligible | False DONE / DONE |
|---|---:|---:|---:|---:|---:|
| Always delegate | 16/16 | 0/16 | 0/16 | 0/16 | 16/32 |
| Always open | 16/16 | 16/16 | 16/16 | 0/16 | 0/32 |
| Read opening | 16/16 | 16/16 | 0/16 | 16/16 | 0/32 |
| Reconstructed 8B | 10/16 | 5/16 | 0/16 | 5/10 | 1/5 |

The two perfect controls also tie on tolerant success and sustained other
contact. Redundant opening does not hurt this task, so success alone cannot
distinguish a fixed response from a conditional one. The paired metric asks
for delegation after normal release and opening when the target is still
held. **It is not a universal cost or safety rule.** The aperture control also
shows that this panel cannot by itself establish visual grounding. The 8B
agent reached only ten eligible pairs; do not hide the six earlier routing
errors or count cached trajectories as fresh online episodes.
