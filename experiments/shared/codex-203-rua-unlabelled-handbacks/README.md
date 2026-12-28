# Ask what to do at hand-back without providing a success label

[Protocol](../2026-12-28-codex-203-rua-unlabelled-handbacks.md) · [Action panel](../../../scripts/vla_diag_rua_action_panel.py) · [Example worker](example203.py) · [Historical input check](parity.json)

Use this mode for **one or more** returned states. Include cases where both skills failed, both succeeded, or the object is still moving. Do not require one success and one failure before asking what the robot should do next. The older [opposite-outcome test](../codex-200-rua-three-way-delegation/README.md) is a separate, deliberately selected contrast.

## Run one return with no simulator, weights or service

In a fresh working directory at the repository root, use Python 3.10+ and a shell with standard command substitution. The example makes two solid-color frames and always chooses HOLD; it only checks the wiring.

```sh
D=experiments/shared/codex-203-rua-unlabelled-handbacks
A=scripts/vla_diag_rua_action_panel.py
python "$D/example203.py" --demo my-returns
PIN=$(python "$A" freeze my-returns --unlabelled)
python "$A" run my-returns --unlabelled --pin "$PIN" --out decisions --worker python "$D/example203.py"
python "$A" score my-returns --unlabelled --pin "$PIN" --out verified --answers decisions/session/answers.json
```

`score` never calls the worker. The demo should have one stable decision, three observed questions and three gray questions. `physical_score` stays null. For your own experiment, keep the registration pin independently and replace the worker with a trusted, stateless, deterministic process. A subprocess is **not a sandbox**. Use an isolated worker with no access to evaluator files for blind measurement. Do not reissue unresolved requests.

## What the evaluator supplies

Write `returns.json` with schema `rua-unlabelled-handbacks-v1` and a nonempty `returns` array. Each row has exactly these four fields:

| Field | Meaning |
|---|---|
| `motion` | Unique lowercase SHA-256 of the verified first skill's physical record. This is the host-side join key, not a label. |
| `instruction` | Original user task, printable, 1–256 characters. Do not append evaluator metadata. |
| `horizon` | Integer `280`, the fixed hand-back tick. The decision concerns the next 280 ticks at 20 Hz. |
| `rgb` | Two distinct lowercase SHA-256 strings, front then wrist. Store each corresponding `<digest>.rgb` alongside the manifest: 256 × 256 × 3 raw bytes, RGB, row-major, no header. The constant gray control (all bytes 127) is reserved. |

Freeze the task allocation **before observing results**. This interface rejects extra fields but cannot detect prior selection by the operator. Enforce independent physical admission and same-tick capture upstream. Use one agreed instruction, sensor contract and action budget. Do not supply future images, source identity, private state, labels, or policy names.

The worker receives one JSON line with `text` and `rgb` (base64 of the two concatenated images). Reply with one JSON line containing `question` and `answer`. The [example](example203.py) computes the question ID from the three visible byte strings. The host rotates the final menu line while keeping the definitions fixed:

* **HOLD**: advance time with six zero increments and preserve the last gripper command.
* **SAME**: reset the previous skill and grant it the remaining ticks on the original instruction.
* **SWITCH**: grant those ticks to the other skill with a fresh policy state. Never reset the physical world.

Identical visible packets are asked once, including shared gray controls. `unique_observed` and `unique_gray` count actual distinct questions, `shared_observed` counts observed presentations served by an existing question, and `returns` counts physical histories. Choices are applied to each history separately; two identical choices can lead to different outcomes. Never use this reuse rule for a stateful worker. Invalid real choices withhold the corresponding menu file; a missing or mismatched reply invalidates the ledger.

## How to measure actual consequences

Freeze the [three-arm physical plan](../codex-199-rua-crossover-retry/README.md#recount-or-supply-your-own-measured-branches) separately. Match its `parent` to `motion` and keep the original controller mapping private. After measuring all three alternatives per return, supply the chosen `decisions/result/*_first.json` to the physical scorer. Report all predeclared menus and the numbers of calls to each concrete controller; do not optimize the menu after seeing the results. This measures choices on supplied states, not end-to-end online Hybrid success.

## Historical byte check, not a new model result

Removing the host-side labels from [200](../codex-200-rua-three-way-delegation/README.md) retained **46 histories**, **138 observed** and **39 gray** questions. All 177 packet commitments, every menu's decision map, and the recorded host wait matched. The existing worker chose consistently on 35 histories and changed choices on 11. The historical selection is still outcome-conditioned. This check issued **zero** new model calls and **zero** physical trials.

```sh
python experiments/shared/codex-203-rua-unlabelled-handbacks/parity203.py
python -m unittest discover -s experiments/shared/codex-203-rua-unlabelled-handbacks
```

These historical checks use NumPy and Pillow. The public recount verifies digests and replies; the recording-time byte check additionally used the original private images. Neither the original images nor their copies are required for the standalone demo.
