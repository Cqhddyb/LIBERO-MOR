# 第三方 RUA 过程卡 / One report from a sealed four-table run

[登记](../2026-12-31-codex-366-rua-process-report.md) · [导出程序](../../../scripts/vla_diag_rua_process_report.py) · [接入上层](../codex-322-rua-tabletop-participant/README.md) · [口径与重试证据](../codex-365-rua-retry-witness/README.md) · [测试](test366.py)

**不用改代码或重跑仿真。** 在完整仓库根目录使用 Python 3.10+，只需要标准库。每次输出一个封存面板：`report.html` 可离线查看或打印，`card.json` 保留分子、分母、时钟和证据摘要，`positions.csv` 定位每次控制权交还后的行为。无需 GPU、API、模型、外部源码或 Git 历史。网页不发网络请求。GitHub 上请先下载 HTML 再在浏览器打开。

## 看一份完整的结果

[8B 迁移过程卡](transfer-8b/report.html) · [汇总](transfer-8b/card.json) · [逐位置记录](transfer-8b/positions.csv) · [332 原报告](../codex-332-rua-tabletop-transfer/README.md#full-qwen3-vl-8b-instruct-result--4040-blocks)

```sh
python -B -I -S scripts/vla_diag_rua_process_report.py --example transfer-8b --verify experiments/shared/codex-366-rua-process-report/transfer-8b
```

8B 迁移的 1,916 段已派技能都按拍归还，仍只有 422/640 个位置严格通过，且同一复位的四种指令与首放组合全部通过的只有 18/160。第 **5** 和 **7** 个编号（从 0 起，按 `position` 查找）是同一指令、不同首放，两次重试均严格通过。5 号是再搬运挽回，7 号从一开始就放对，重试段没有夹指触及目标。449 号在首问停止，没有后两段。不能拿交还率、重试成功率或后两段的缺失值代替严格终态。

## 换成自己的代理 / New participant

Use the original [322 host and registered pilot](../codex-322-rua-tabletop-participant/README.md) for a **fixed-skill supervisor**. Retain `PLAN` independently before execution and `SEAL` from the organizer's sealed host ledger, not a combined worker receipt. Run this offline on the evaluator, not in the policy process. Only a complete ordered set of 16 pilot positions with the original cameras, skills, action budget, checks and replay is accepted. An early refusal is a verified stop; a disconnect, unknown execution or missing return is not. Do not retry it. The reader does not run an executable or open a new participant enrollment.

```sh
python -B -I -S scripts/vla_diag_rua_process_report.py --ledger "$OUT/ledger.json" --plan "$PLAN" --seal "$SEAL" --out my-report
```

- Use a **new** output directory; replace `--out` with `--verify` to compare all three files, or omit both to print the JSON. Inputs are canonical JSON or `.gz`. For a dedicated plan that requires worker evidence, also supply `--worker "$WORKER" --worker-seal "$WORKER_SEAL"` together as in [328](../codex-328-rua-tabletop-audit/README.md). Do not attach a joined CPU receipt as a dedicated worker.
- With a generic host enrollment, the participant identity is **declared**, not authenticated. The report never infers a model from a path. If the worker did not supply service timing the field stays `null`, not zero. The two built-in pilot examples additionally verify the published worker calls against [329](../codex-329-rua-tabletop-small-peer/README.md) and [330](../codex-330-rua-tabletop-paired-peers/README.md). Reading a CPU pilot through its host ledger alone is deliberately weaker, despite identical physical outcomes.
- This is **not** an unrestricted coding agent, a Direct/Hybrid comparison, continuous-physics Pace, or an OOD claim. Do not import other controller families' traces as 322 ledgers. For two writers with continuous commands see [Open Control](../../../docs/vla_diag_rua_open_control.md); for [control permissions, camera and budget checks](../../../docs/vla_diag_rua_fairness.md) use the separate conformance tests. No new participants, physical trials, or tasks were added.

To test the external CLI on the public 8B **host only**, without a prepared report or worker selection:

```sh
python -B -I -S scripts/vla_diag_rua_process_report.py --ledger experiments/shared/codex-330-rua-tabletop-paired-peers/pilot/ledger.json.gz --plan db4ab3ba20a06d22c670eb3fed4b1894756acec622ad16d4b2f07a336f18dfb1 --seal 4cac5d552183cbd50982a28f55050a3de4f2fbc31e1b2aa50944acd3f65da4af --out my-host-report
```

## 两个先导分别验收，不与迁移集相加

| 已有记录 | 交还 / 实发 | 首问 / 次问停止 | 严格完成 | 已执行重试 / 可配对重试 | 仅重试 / 仅等待成功 |
|---|---:|---:|---:|---:|---:|
| [2B 先导](pilot-2b/report.html) · [CSV](pilot-2b/positions.csv) | 40/40 | 3 / 2 | 4/16 | 3 / 2 | 1 / 1 |
| [8B 先导](pilot-8b/report.html) · [CSV](pilot-8b/positions.csv) | 48/48 | 0 / 0 | 9/16 | 5 / 5 | 3 / 2 |

两个先导各有四次复位、同一物体对。**为什么已执行和可配对不一样？** 2B 先导 6 号在 560 拍才拒答，之前重试段已经执行。A 的放置条件在 560 拍成立，却没有确认抓握。记录必须保留中段及相应时钟，同时 B 去向、终态和等待对照均留空。15 号同样在 560 拍停止，但中段是等待。4 号在 280 拍停止，连中段都没有。一个面板中止得更多时，不能只比总耗时。

## What to inspect

- `diagnosis.outcomes`: rates belong to positions, pairs or resets as labeled. `required_switch_strict` counts pairs requiring different first choices at the **requested** B route, with both choices and strict endpoints correct. `first_loss_strict` gives the earliest point with no measured successful continuation. An abstention can happen after all options were already lost.
- `middle`, `stage`, `contact_a`, `held_560`: issued action, deepest confirmed event, any finger contact with A during ticks 281–560, and placement plus release in the final ten ticks of that segment. `not_requested` means wait. A blank field is unavailable, not a failed observation. Even for a stopped second choice, both B continuations must agree through tick 560 with replayed commands, state and events. This checks an archive, not the truthfulness of a host.
- For **completed retries only**, `matched` compares the actual choice with waiting for 280 ticks under the same **executed** B route. `gain`, `both`, `loss`, `neither` partition that set. `recovered_with_carry` and `retained_uninterrupted` apply the narrower [365 evidence conditions](../codex-365-rua-retry-witness/README.md). They are not assumed equal to `gain` and `both` on other runs. Unobserved bins can be absent from JSON histograms. CSV booleans are `1/0`, with empty cells for no applicable observation.
- `clock_ns`: sum per-position control wall time. Camera and blocking are inside it; exchange is inside blocking, service inside exchange. Do not add nested costs. The simulator stops during inference. `control_minus_simulated` can be negative even with long waits. No estimate of isolated model compute. The control clock excludes reset, judging, renderer close and offline replay.

```sh
python -B -I -S scripts/vla_diag_rua_process_report.py --example pilot-2b --verify experiments/shared/codex-366-rua-process-report/pilot-2b
python -B -I -S scripts/vla_diag_rua_process_report.py --example pilot-8b --verify experiments/shared/codex-366-rua-process-report/pilot-8b
python -B -I -S -m unittest discover -s experiments/shared/codex-366-rua-process-report
```

The three built-in examples reproduced byte-for-byte after line-ending normalization with CPython 3.10 and 3.14. `canonical` hashes the canonical JSON object. It differs from the `sha256_lf` digest of the human-formatted JSON file. A report is not a signed host ledger. No `--example` result is accepted as a participant submission.
