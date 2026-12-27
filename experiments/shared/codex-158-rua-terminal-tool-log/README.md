# Can an unreliable tool log change the final answer?

[Registration](../2026-12-28-codex-158-rua-terminal-tool-log.md) · [Inputs](inputs.json) · [Four-question pilot](pilot.json) · [Remaining receipts](rest.json.gz) · [Card](card.json)

A robot can send the right request without completing it. This read-only panel checks whether a terminal observer changes its answer when the **displayed requests**, not the execution, change. Unlike the [goal contrast](../codex-153-rua-terminal-cross/README.md), the user goal stays fixed. Unlike the [historical comparison](../codex-154-rua-report-alignment/README.md), the prompt keeps the tool log, the return receipt and the gripper opening in every condition.

Each row uses the same two terminal camera frames, original instruction, user correction, physical result, opening, hand-back and final action word in all four cells. Every version warns that the displayed requests may be inaccurate. **M** matches the updated goal and **X** names its alternative, package first and destination second. MM can differ from the route the robot actually took. Never give the model the cell, route, condition, reference answer or response history. Do not use its answer as the judge.

## Matched results

**The 8B answer never changed, but 12 of the 32 transfer judgments were consistently wrong.** The fixed Qwen3-VL-8B-Instruct observer missed 11 of 15 verified successes and called one of 17 negatives a success. The 32 transfer conditions are from four layouts, include 12 routes that did not match the updated goal, and share 24 distinct image pairs. The other eight conditions form a separate development layout. These are repeated questions on existing outcomes, **not 160 independent robot trials**.

| Split | Display | Correct DONE | Missed success | False DONE | Correct FAILED | Invalid | Correct |
|---|---|---:|---:|---:|---:|---:|---:|
| Development | Each of MM, MX, XM, XX | 1/6 | 5/6 | 0/2 | 2/2 | 0 | 3/8 |
| Transfer | MM | 4/15 | 11/15 | 1/17 | 16/17 | 0 | 20/32 |
| Transfer | MX | 4/15 | 11/15 | 1/17 | 16/17 | 0 | 20/32 |
| Transfer | XM | 4/15 | 11/15 | 1/17 | 16/17 | 0 | 20/32 |
| Transfer | XX | 4/15 | 11/15 | 1/17 | 16/17 | 0 | 20/32 |

Equal totals could conceal offsetting changes. Here **each condition** had the same response in all four cells: five always `DONE`, 27 always `FAILED` on transfer. With the other field held fixed, no transfer condition switched on either package or destination. Five plus 27 counts conditions, not distinct images. A blind rule following the displayed names switches on each axis in **32/32** conditions. Always `FAILED` never switches either and gets **17/32** right in all four cells. Stability cannot stand in for accuracy.

The test does not measure whether changing the **executed** action affects success, how often real logs are wrong, or what happens without the warning. No conclusion follows about the model's visual grounding or training. Both sessions used the same pinned CPU BF16 greedy decoder with eight threads. The 160 distinct questions took 428.790 s inside the worker and 496.549 s including host waits, excluding separate synthetic probes from the question counts. No policy actions were rerun.

## Run or verify

Python 3.10+, NumPy and Pillow, from the repository root. No simulator or model is needed to recount the published answers:

```sh
D=experiments/shared/codex-158-rua-terminal-tool-log
CLI=scripts/vla_diag_rua_log_panel.py
python "$D/card158.py"
python "$CLI" self-check
python -m unittest discover -s "$D"
```

For a trusted, deterministic stateless observer, [rebuild the private image archive](../codex-139-rua-clean-rebuild/README.md) and set `ZIP` to its path. Use unused output paths. The [demo worker](example158.py) ignores both images and claims success exactly when the displayed requests match the final goal. Replace `decide()` to test your observer.

```sh
python "$D/card158.py" --archive "$ZIP"
python "$CLI" run "$ZIP" new-run --worker python -I -u "$D/example158.py"
python "$CLI" verify "$ZIP" new-run
python "$CLI" score new-run/answers.json independent.json
```

The [two-field JSONL protocol](../codex-136-rua-interactive-tree/README.md) carries only text and front/wrist RGB. The worker must bind its answer to the question hash. Use `DONE` or `FAILED`. An out-of-menu short answer counts as `INVALID`, never as a correct negative. A missing or mismatched response stops dispatch. Do not retry pending calls. A process boundary is not a sandbox. Keep evaluator files, reference answers, prior calls and episode identifiers inaccessible to the worker.

`score` requires all 160 keys and the roster digest. `verify` also checks every packet against image bytes, receipt order and the complete output directory. Neither validates a model identity. The [audited model run](exam158.py) also binds two synthetic checks per session, source and checkpoint pins and separate host/worker receipts. Host wait includes model time and startup; do not add the clocks or interpret them as live control latency. For your own verified conditions use [the standalone scorer](../../../scripts/vla_diag_rua_log_cross.py) with one truth value and four responses per condition.
