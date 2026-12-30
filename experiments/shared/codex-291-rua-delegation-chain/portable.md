# RUA: which decisions survive the entire hand-back check?

Check the SHA-256 supplied separately before extracting. Run these commands inside a fresh extraction, using Python 3.10+ and its standard library:

```sh
python -B -I -S feedback.py smoke
python -B -I -S feedback.py verify
python -B -I -S chain.py
```

`smoke` runs a local artificial two-image worker with no model weights. `verify` checks the archived decisions against the measured first-object windows and original final state. `chain.py` also recomputes the initial selection from its recorded four scores, then checks the intersection **on the same request**, with an independent bit-mask implementation. Use `--json` for the full output of either verification command. The package omits raw views, model checkpoints, action tapes and host configuration. It does not run a simulator or reproduce model logits.

## Read the transfer table

* `selected`: the initial tool is the correct left/right assignment on the **exchanged layout**. It is not a both-layout score. `feasible` requires the intended recorded tool to have met the user's strict goal at the end of the 560-tick tape. This includes execution, not just a tool name.
* `paired`: the same user instruction gets a correct continue decision and a correct wrong-bin report on the two independently measured split placements at hand-back. An unclear physical pair cannot pass. `joint` is the intersection of these three checks. `both_goals` asks for both split intentions at the same start. `both_menus` requires overlap under both letter assignments, not similar averages.
* `selected_branch` separately examines the originally selected split tool. A shared-bin tool has **no recorded hand-back view in this panel**; it is marked `unobserved_shared`, not counted as a failure to detect. A tied choice is `no_dispatch`. `strict_interrupt` counts valid requests to stop or review that would block a measured success; `strict_invalid` is separate. These are **not** executed corrective actions.
* `coverage` groups object combinations across the admitted work surfaces. `both_goals_all_available` uses only admitted surfaces. For the literal four-surface requirement read `both_goals_all_four / four_surfaces`. Omission rows are counts with changed denominators, not independent replications.

**中文速查**：先看 `feedback.py verify` 的同文双判，再看 `chain.py` 的逐题交集。一个模型可以在某些题选对，在另外一些题看出误投，两个数字不能直接相乘。这里问的是同题能否同时满足。执行的是原动作带，反馈不是在线训练或重试；模型不接收裁判真值。接入自己的双目、控制轨迹和工作端，请看 [反馈接入指南](../codex-290-rua-feedback-guard/portable.md)。
