# A legal tool call is not necessarily a response to the user

[Registration](../2026-12-28-codex-166-rua-single-label.md) · [Paired roster](inputs.json) · [Pilot](pilot.json) · [Rest](rest.json.gz) · [Diagnostic card](card.json)

**The 8B worker returned a legal tool name on 3/64 mixed menus and 64/64
name-only menus. But all 64 name-only replies were `RETRACT`.** Every
request to keep and lift the package succeeded as a choice; every request
to finish placing it failed. Format compliance alone hid this distinction.

## What changed?

Take each [mixed menu](../codex-164-rua-intent-format/README.md), remove
the unrequested label from the heading and options and keep everything else:
the history, opening, user update, camera pair, two actions, order and final
sentence. When the question asks for a letter, hide the names. When it asks
for a name, hide the letters. Keep the original answer checker. Reuse all
mixed responses. Neither worker saw the reference labels, fault or physical
scores. Across each model's 160 questions, input length fell from 64,160 to
62,960 tokens. This tests the presentation as a whole, **not** one token,
architecture, model size or hardware latency.

## Transfer only

The 16 supplied hand-backs are four layouts of **one** object graph. Each
format includes both intents in both orders, or 64 questions. A correct
choice must be legal and select the [verified continuation](../codex-163-rua-living-intent/README.md).
Invalid replies are not executed failures. `Both orders` requires the same
intent to be satisfied under both orderings; `All four` also requires the
opposite intent to pass both. `Mixed → single` pairs the same questions.

| Worker | Requested | Legal /64 | Correct /64 | Correct gained / lost | Single: place /32 | Keep /32 | Both orders /32 | All four /16 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 2B | letter | 64 → 64 | 22 → 43 | 23 / 2 | 13 | 30 | 14 | 0 |
| 2B | name | 0 → 32 | 0 → 17 | 17 / 0 | 16 | 1 | 0 | 0 |
| 8B | letter | 64 → 64 | 47 → 44 | 0 / 3 | 12 | 32 | 16 | 0 |
| 8B | name | 3 → 64 | 1 → 32 | 32 / 1 | 0 | 32 | 16 | 0 |

- When `RETRY` came first in name-only menus the 2B worker produced **32/32
  invalid** responses. With `RETRACT` first it produced 31 `RETRY` and one
  `RETRACT`. Out-of-vocabulary replies are recorded as `INVALID`; the logs
  do not specify their raw wording. Do not treat them as legitimate actions.
- With letters, changing from mixed to single changed the actual choice in
  25/64 legal pairs for 2B and 3/64 for 8B. With names that comparison is
  **undefined** for 2B and 1/3 for 8B. Do not credit improved syntax as a
  switch between tools. In the single-label condition changing both the
  visible vocabulary and required output changed the action in 16/32 and
  12/64 legal pairs, respectively. This is a different comparison.
- The four development states yielded 11/16 correct letters for both
  workers. Names were correct in 4/16 (2B; eight invalid) and 8/16 (8B;
  none invalid). Neither worker passed all four questions on any state.

These are 320 new decisions by two frozen Qwen3-VL-Instruct workers and
320 reused decisions, **zero new physical trials**. This conditional panel
does not test whether a planner would have reached these states. A text-only
rule can use explicit intent and action descriptions. Do not call this
visual grounding, autonomous task success or a Pace result.

## Use the same interface for a new worker

Run from the repository root with Python 3.10+, NumPy and Pillow:

```sh
D=experiments/shared/codex-166-rua-single-label
CLI=scripts/vla_diag_rua_intent_format.py
python "$D/card166.py"
python -m unittest discover -s "$D"
python "$CLI" --menu single self-check
```

For real packets, [make a compatible private archive](../codex-139-rua-clean-rebuild/README.md).
Here `WORK` is a private working directory. If you already have a verified
mixed session, **reuse** it. Otherwise start with the same worker in the
[mixed protocol](../codex-164-rua-intent-format/README.md) in `$WORK/mixed`.
Keep the worker isolated from outputs, references and prior prompts.

```sh
ZIP="$WORK/tree40.zip"
EXAMPLE=experiments/shared/codex-164-rua-intent-format/example164.py
python "$D/card166.py" --archive "$ZIP"
python "$CLI" --menu single run "$ZIP" "$WORK/single" --worker python -I -u "$EXAMPLE"
python "$CLI" --menu single verify "$ZIP" "$WORK/single"
python "$CLI" compare "$WORK/mixed/answers.json" "$WORK/single/answers.json" "$WORK/paired.json"
```

`compare` pairs by the original question digest and checks the two complete
answer sets, not model identity. Verify each session separately. The example
always selects the first item. The real-packet check matched the synthetic
control: 32/64 correct and zero correct in both orders in every cell, no
change of action when the extra column disappeared. This is a protocol
check, not another planner. Never resubmit an uncertain request.
