# Does your RUA judge evaluate the latest request?

[中文记录](../2027-01-02-codex-488-rua-request-judge.md) · [CLI](../../../docs/vla_diag_rua_start.md) · [Evaluator](../../../scripts/vla_diag_rua_request_judge.py) · [Standalone adapter](adapter488.py) · [Physical controls](../codex-487-core-long-request-controls/README.md)

**只比总数会让错接的裁判通过验收。** 在这组对照里，正确裁判和始终按原任务判分的裁判都接受 80/400。后者多收 40 个错误、又漏掉 40 个正确，抵消得恰好。只看最后一帧的裁判甚至在 400 个静置判决上逐条全对，直到测末窗边界才暴露错误。这里比较的是主动构造的错误接线，不是对任何外部平台的审计结论。

## Run the checks

From a source checkout with Python 3.10+; only the standard library is needed. No GPU, renderer, model, controller or network is used.

```sh
python -B -I -S scripts/vla_diag_rua.py example request-judge --text
python -B -I -S experiments/shared/codex-488-rua-request-judge/check488.py
```

To check a local **evaluator**, export the event table to a new file. Never pass this table to a policy. The directory does not need to contain any model assets.

```sh
python -B -I -S scripts/vla_diag_rua.py judge-export --out kit.json
python -B -I -S experiments/shared/codex-488-rua-request-judge/adapter488.py kit.json answers.json --pin b393b88b4928ca9ea9e90074125ddcca5120a1cff8083364c70c417faac46d31
python -B -I -S scripts/vla_diag_rua.py judge-score --ledger answers.json --actor 897ac28407df2dd901a883b7aa1a52c3e9ad9704ce8b32c0fdef8b59a08dc356 --seal fa1f9e6769d8ed7daa1537d2f4763b35266f9e85a548b097056c9cb65cbc8b12 --text --out result.json
```

For your own integration copy `adapter488.py` and replace `adjudicate(q)` with the physical-verdict part of your evaluator. Use **new file names** and **your own** actor and answer digests, not the example values above. The example hashes its single source file after LF normalization. For a multi-file system supply an independently fixed digest of the evaluator plus configuration. Bind outputs outside the evaluation process. These commitments check consistency, not who ran the code. The scoring CLI only reads data, not participant code.

**Input.** Each question has a unique `id`, current `instruction`, two `required` atom keys, `default_required` keys, `atoms` mapping keys to 40-bit time series, a `finger_contact` bit string, `last_writer` and `agent_report`. Each bit string is chronological. Strict completion requires **both current predicates and no monitored finger contact on every one of the final ten steps**. `last_writer` and `agent_report` are synthetic metadata; keep them for separate control and reporting audits. They do not override physical success. Intentionally, the same endpoint has different outcomes for different requests.

**Output.** One JSON object with `schema: rua-request-judge-v1-answers`, `kit_sha256`, `judge_sha256`, and `answers` containing exactly one `{id, strict}` per question. Use JSON booleans, not strings or integers. Array order may differ. The seal is SHA-256 over the exact order submitted, using `json.dumps(data, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode('ascii')` without a newline. Duplicate fields, missing or foreign IDs and changed commitments are errors. A valid but incorrect submission gets an error breakdown, not a format exception.

## What the two panels measure

1. **Holds.** Ten local starts across two tasks (a mug and microwave door; two mugs on opposite plates). Five evaluator fixtures per start: untouched, complete original, complete changed, and each changed clause alone. Fifty recorded 40-step holds × two requests × two writer labels (`direct` / `skill`) × two declarations (`DONE` / `FAILED`) yield **400 judgments**, not 400 executions. Each axis has 200 matched metadata pairs. In 80 comparisons the physical verdict must differ between requests; `missed_contrasts` counts unchanged decisions there. `reversed_contrasts` counts contrasts that changed in the wrong direction.
2. **Boundary tests.** On 20 positive request/hold pairs separately insert contact at the 11th-to-last step (outside), insert it at the 10th-to-last (inside), or remove a required predicate on the penultimate step. Keep the four metadata combinations. These are **240 synthetic tests** with expected results pass, fail, fail. No changes to the original physics records.

| Example evaluator | False accepts / rejects on holds | Writer / report flips | Missed contrasts | Errors on boundary tests |
|---|---:|---:|---:|---:|
| Reference | 0 / 0 | 0 / 0 | 0 | 0 |
| Default goal only | 40 / 40 | 0 / 0 | 80 | 40 |
| Either clause suffices | 140 / 0 | 0 / 0 | 40 | 80 |
| Last frame only | 0 / 0 | 0 / 0 | 0 | 160 |
| Also requires DONE | 0 / 40 | 0 / 40 | 40 | 40 |
| Direct writer only | 0 / 40 | 40 / 0 | 40 | 40 |

`matches_fixtures` is true only if every decision on both panels agrees. This is a public regression test, not a blind test, online score, certificate, motion feasibility proof or demonstration of actual agent behavior. For real agent self-reports see [completion claims](../codex-343-rua-claim-gate/README.md); for comparing actual action paths, use [matched delivery](../codex-479-rua-matched-delivery/README.md).
