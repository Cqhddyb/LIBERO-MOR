# Same outcome, different account of the goal

[Registration](../2026-12-28-codex-178-rua-equivalent-update.md) · [Original live trials](../codex-176-rua-tray-hybrid/README.md) · [Frozen questions](freeze.json) · [Card](card.json) · [Scorer](../../../scripts/vla_diag_rua_equivalent_update.py)

**For the same 45 successful transfer endpoints, the observer said `DONE` 23 times when the user kept the destination and zero times when the user corrected it.** In the original live panel the two groups had different motions and outcomes. Here the observer gets both versions of the request at **every** endpoint. The commanded actions, gripper opening, final front and wrist images, tool history, unverified return receipt, decoder and question stay fixed. Only the initial destination and update text change. This exploratory check was registered after inspecting the live panel. It measures a reporting discrepancy for one worker and two templates, not how a new instruction would have affected motion.

For example, when the final request is to put the pudding on the plate:

| Initial instruction | User update | Final requirement |
|---|---|---|
| Put the pudding on the plate | Keep the original destination | Plate |
| Put the pudding in the tray | Use the other destination instead | Plate |
| Put the pudding in the tray | Keep the original destination | Tray |
| Put the pudding on the plate | Use the other destination instead | Tray |

The table abbreviates the text. [Question construction](freeze178.py) uses the exact prior prompts, also for cheese and for a requested tray. The last two rows test a **different** requirement without changing the world. They need not describe the agent's historical intention. They are never used to judge the original motion. An independent ten-tick placement check and absence of terminal target contact determine the label for each destination. Support and the strict check agree throughout these data. If they disagree the adapter refuses the comparison.

## Count requests, not just positive answers

| Split / original update | Endpoints | Strict for actual goal | Original `DONE` | Same goal: keep `DONE` | Same goal: switch `DONE` |
|---|---:|---:|---:|---:|---:|
| Development | 16 | 14 | 4 | 6 | 0 |
| Transfer, original keep | 32 | 18 | 10 | 10 | 0 |
| Transfer, original switch | 32 | 27 | 0 | 13 | 0 |
| **Transfer total** | **64** | **45** | **10** | **23** | **0** |

- The 64 transfer endpoints share eight starts in two workspaces. Of the 45 successes, 23 answers changed from `DONE` to `FAILED` and 22 stayed `FAILED`. None changed in the other direction. The effect is present in both workspaces (9/22 kitchen, 14/23 study) and in normal and interrupted release (14/28 and 9/17). These are overlapping views, not independent replications.
- The 19 physical negatives were all reported as `FAILED` in both wordings. All 64 alternative-destination labels were negative, and the observer said `FAILED` for all 128 such questions. There were no invalid responses. No positive alternative-destination example was available.
- When the two destinations have **different** labels, a constant reply cannot answer both correctly. The observer passed 23/45 such pairs with the keep wording and 0/45 with the switch wording. Always saying `FAILED` also gets 19/64 sets of four questions completely right, exactly the observed four-way score. For the switch wording, false `DONE` among `DONE` is **undefined**, not zero.
- A change to the initial request and update together does not isolate a single word or prove visual grounding, training exposure or an architectural limitation. The same physical history is compatible with different evidence about the final goal; history itself may be used as a shortcut.

## Recount or evaluate another deterministic observer

Python 3.10+, NumPy and Pillow. From the repository root use a new directory for the export:

```sh
python experiments/shared/codex-178-rua-equivalent-update/card178.py --export observer-example
python scripts/vla_diag_rua_equivalent_update.py observer-example/transfer.json
python -m unittest discover -s experiments/shared/codex-178-rua-equivalent-update
```

1. Register the complete set of requests before running a worker. Archive the original answer, its visible-input digest and the independently checked physical verdict for **each** of two possible destinations. Use the exported `endpoints` array as a schema. Keep hidden verdicts and identifiers outside the model input.
2. Freeze one observer context per endpoint. Hash the ordered four fully rendered inputs, including observer version, images, object, history and gripper opening. Verify equality of the invariant fields and both semantic mappings separately. The scorer checks the supplied bindings, not their source images.
3. Fill `answers` with both wordings of both destinations. Reuse the original reply, ask each new visible input once, and map a returned but illegal string to `INVALID`. A missing reply is **not** an invalid reply. Missing, duplicate, unregistered or conflicting answers fail the recount. Use separate files for development and transfer. This is for stateless deterministic calls, not evolving dialogue memory.
4. Read `actual.by_truth.positive.responses`, `actual_to_alternative.keep.flipped.both_correct` and the corresponding switch field alongside `original`, `alternative` and `constants`. `n` is the numerator, `d` the number of opportunities. When `d=0`, `rate=null`.

The two [pilot](pilot.json) and [remaining](rest.json.gz) batches contain 12 and 228 new questions. Exactly 80 original answers were reused: **320 unique inputs, 80 old physical trials, zero new physical trials**. All new questions used the same offline 8B CPU BF16 greedy worker with matching synthetic replies. The 240 synchronous waits totaled 569.784 s (557.255 s inside the worker), with 83,520 input and 480 generated tokens. These waits are not deployment latency, new simulated time, or costs to add to the live episodes. Raw images and private motion tapes are not in the public recount.
