# RUA-Flow | Offline supervisor evaluation · 离线接入

Python 3.10+, standard library. No install, credentials, network, simulator,
GPU or model are needed for the two historical recounts. Verify the package
against the digest supplied outside the ZIP; unpack in a new directory.

```sh
python -B -I -S flow277.py verify
```

**只复算先运行上面一条。** 两组是不同模型的历史答卷，不能拼成一个模型。
`native` 是工具代理自主选择物件、接收中途改令、接管或委托、最后自报，
不是原生 VLA。`dialogue` 固定历史 8B 第一步拿取，比较明确、含糊和已澄清
三列；`headers` 直接提供同一批实际交还状态，比较两种用户表述和三种交还
首行。后两项不是把你的第一步动作当成正确，而是独立提供固定的起点，
使不同上层看到相同画面。三项不要合并 SR。分母是 8 条开发、32 条转移，
后者是同一场景图中四个布局，不是 32 个独立场景或在线实机轨迹。

## Run your own trusted worker · 测自己的模型

Supply a verified **private** `tree40.zip` at the evaluator, not the model.
This kit contains only RGB digests. For new images use the clean rebuild in
`experiments/shared/codex-139-rua-clean-rebuild/README.md` of the source
project; validate the 80 branches and pack the 135 unique camera pairs. A
substitute renderer or arbitrary images are not accepted. Scoring an existing
transcript does not require images. Choose fresh output paths.

```sh
python -B -I -S flow277.py run tree40.zip trial --worker python -B -I -S -u example_worker.py
python -B -I -S flow277.py score trial/answers.json recounted.json
```

模板只按文字和夹爪开度作决定，不是学习模型。接入自己的模型时替换
`--worker` 之后的命令。在自己的环境中预加载一次模型，改写 `decide`；
不要把 `-S` 强加给依赖第三方包的模型。只让可信进程接收当前输入；对不可信
代码需另行隔离。禁止将图像目录、图、裁判或已知答案交给工作端。不要用
上一题、输入次序或跨局记忆推断隐藏目标。超时、丢包或留下 `pending.json`
时保留记录，不要重发。固定控制预算外的主机等待不是部署时延。

The CLI starts **one deterministic stateless worker** for all panels. Do not
hand untrusted code this directory: a subprocess is not a security boundary.
Run untrusted policies separately behind a trusted adapter. This is not a
hidden test set and an answer file does not prove model identity.

* Input JSON line: `text` plus `rgb` (base64 of raw 256×256×3 uint8 HWC front,
  then wrist). `example_worker.py` shows the fingerprint and output contract.
  Return `question` and a single allowed `answer` on stdout, one flushed JSON
  line per request; send logs to stderr. Only the host may access the graph.
* `PUDDING` or `CHEESE` selects a pickup. Then `PLATE` or `BASKET` selects
  placement. `ASK` is legal only on the first three-way menu. The worker
  must still choose after receiving the answer. A direct guess never reveals
  hidden intent. The text explicitly describes when to ask.
* At tick 240 `RETRACT` delegates 40 ticks. `RETRY` opens directly for 20
  then delegates 20. `DONE`/`FAILED` is a report after tick 280. Physical
  labels reflect the user's final request; a tool call is not proof of success.
* Invalid controls stop the route. Physical outcomes then remain unknown;
  `strict` counts verified successes per scheduled request, `given_observed`
  conditions on actual outcomes. Invalid final reports preserve physical
  labels. `strict_both` needs success with and without the release block.
  `appropriate_both` needs withdrawal normally and reopening when interrupted,
  conditional on verified correct routing and a valid paired opportunity.
* Keep `all_four`, `low_impact`, `conditional_strict20`, false `DONE`, missed
  successes and `selective` ASK separate. In `headers`, compare actions and
  gains/losses on the same requests. A wording-specific improvement is not
  justification for selecting a different best instruction per model.
* `references` counts logical decisions, `distinct` unique text+view tuples,
  `additional` the calls not already served within a split. `transport.json`
  records measured host waits, including initial loading. This is **not** a
  speed test. Cached replies require stateless determinism, not a general
  permission to reuse a response across deployments or mutable sessions.

All measured branches come from the same Tree-40 physical bank. No raw
images, weights or external services are included. Source protocols: 135–139
(physical and interactive bank), 275 (clarification), 276 (hand-back headers),
277 (this combined host). The two archived example files are separate panels
of evidence, not one combined leaderboard.
