# RUA · 匿名技能派发离线评测 / Anonymous skill dispatch

**只需 Python 3.10 以上，标准库即可。** 解压到新目录，打开终端，运行：

```sh
python -B -I -S check_dispatch.py verify
```

`opportunities` 先说明题集：248 条请求中两项技能都成功 5 条、都失败 181 条；只有左侧成功 3 条、只有右侧成功 59 条。固定左侧（TBD-VLA）严格成功 8 条，固定右侧（MolmoAct2）64 条。即使每次都选对也只有 67 条，最多比强固定技能多 3 条。`reference` 是两套真实上层在同一批已执行动作上的历史复算，`external_score: null` 表示没有给你的模型打分。这不是在线机器人执行或新轨迹。

`withheld` 不给目标本名示例，`matched` 给正确示例，`misbound` 把搭档的结果错绑给本名。换 A/B 所指的技能时要同步重编码全部示例。`strict_out_of_248` 的两个数均须报告。`binding_consistency.changed` 是改选物理技能的次数。`both_right` 只针对 62 条恰有一套技能成功的题。`two_presentations` 是另一个需两次决策的方案：两个方向的 A 减 B 原始分差再作差，正选左、负选右、相等拒判；`strict` 限已选择项，`lower` 和 `upper` 保留所有请求。不要按成绩挑绑定、删除拒判或把两次调用算成一次。

## Try another controller selector

No installation or network access is required for the evaluator. The optional model is yours. Do **not** give the model this directory: it includes public reference answers and exam outcomes. Use an isolated, stateless worker. The evaluator cannot establish training independence, truthful timing, or confidentiality of an already published exam.

1. Generate one JSON line per unique input. Only send the `text` field to the worker. Keep the schedule and labels with the evaluator. Never resend an already issued or unresolved question.

```sh
python -B -I -S check_dispatch.py questions --out questions.jsonl
```

2. Register your worker ID separately: a lowercase 64-hex SHA-256 of a model revision and decoding contract. For each distinct line, hash the line **without** the newline (SHA-256) to obtain `question`. Record raw next-token logits in A, B order, one finite number for each. Exact ties go to A in the one-call protocol. Measure the request locally and at the host in nanoseconds. Store one JSON object `answers.json` with all 1,366 calls. Template, not an actual measurement:

```json
{
  "schema": "rua-two-controller-logits-v1",
  "schedule": "88be347994a38926099430a8f16d3c8eb7a5d9c3ab0ba5883e5ccca95b5ebdaf",
  "worker": "<WORKER_ID>",
  "calls": [{"question":"<QUESTION_SHA256>","logits":[1.0,2.0],"local_ns":5000,"wait_ns":6000}]
}
```

3. Replace `WORKER_ID` with your registered digest. The evaluator refuses to overwrite an existing output. Record the printed `decision_digest` in a separate log **before grading**. Replace `LOCKED_DIGEST` with this value. Never give your model the grading ledger.

```sh
python -B -I -S check_dispatch.py freeze --answers answers.json --worker WORKER_ID --out decisions.json
python -B -I -S check_dispatch.py grade --answers answers.json --worker WORKER_ID --decisions decisions.json --locked LOCKED_DIGEST
```

4. Report `external_score.answers` for all three roles. Read `only_left` and `only_right` separately. `vs_always_left` and `vs_always_right` are excess strict counts on the same *selected* subset. Do not compare the conditional rate directly with a fixed controller on all 248. `costs` counts each distinct payload once per strategy, while `total` is the global union. Do not add overlapping totals. The historical physical clocks are separate from the selector wait times. The `checksums.json` file detects accidental changes; compare the archive's digest against an independent release record, not just the included index.
