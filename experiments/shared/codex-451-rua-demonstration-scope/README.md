# 哪一层见过这道题？ / Source demonstrations, not model pretraining

[登记](../2027-01-01-codex-451-rua-demonstration-scope.md) · [工具](../../../scripts/vla_diag_rua_lift_scope.py) · [三个示例账本及逐题结果](examples.json)

读者应先分清**执行对照**和**未见示教的迁移**。下表只针对固定技能的动作来源。指令与复位都相同，即使控制器改了六轴或交接时刻，也不变成新起点。

| 原控制 | 示教 → 实测 | 来源关系 | 严格 / 宽松 / 名义末窗（各 4 条） |
|---|---|---|---|
| [439 H](../codex-439-rua-loaded-handback/README.md) | 438-09 → 05 | 同目标与高度，新起点，新工作面 | 0 / 0 / 4 |
| [441 K](../codex-441-rua-grip-fallback/README.md) | 438-14 → 14 | 同一起点、同一请求 | 4 / 4 / 4 |
| [450 C](../codex-450-rua-mixed-transport/README.md) | 438-14 → 14 | 同一起点、同一请求 | 4 / 4 / 4 |

仅两个实测起点、八条不同请求，后两行重复同四个题目。首行的物体和动作也不同；不能据此估计工作面迁移的因果代价。没有接入任何大模型训练记录，三行的模型训练暴露都为 `unknown`。本表为已公布成绩的事后核对。

### 为自己的策略使用

在受信任的仓库根目录运行，Python 3.10+ 标准库，无 GPU 或模拟器。第一条只读核验示例。后两条用于新增实验：先按 [439 等宽](../codex-439-rua-loaded-handback/README.md) 或 [450 异长](../codex-450-rua-mixed-transport/README.md) 的入口冻结计划，**在实测前**独立审核并保管示教账本及其摘要，执行 `enroll`。把打印的 `FROZEN` 交给另一方保存。实测结束后才交原宿主的完整 `evidence` 和 `SEAL`，程序重新验证原始物理报告和冻结归类。

```sh
S=scripts/vla_diag_rua_lift_scope.py
python -B -I -S "$S" example
python -B -I -S "$S" enroll --plan plan.json --pin PIN --ledger ledger.json --ledger-pin LEDGER --out assignment.json
python -B -I -S "$S" score --plan plan.json --pin PIN --ledger ledger.json --ledger-pin LEDGER --assignment assignment.json --frozen FROZEN --evidence evidence.json --seal SEAL --out scope.json
```

- 账本示例见 `examples.json` 每行的 `ledger`。仅接收本阶段由 438 的合格请求组成的动作示教库，不能漏掉库外样本再声称完整。`actor` 是原计划 `actor` 对象的规范摘要；`evidence` 是另行核准的示教来源承诺；`stage` 标明具体阶段；`expected` 是实际采样总次数。`samples` 每个 `request` 仅列一次，`count` 是正整数次数。`LEDGER` 为账本对象规范摘要：`json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False)` 的 UTF-8 SHA-256，不含文件末行换行。摘要不能代替来源审计。
- 无账本时两步均省略 `--ledger` 与 `--ledger-pin`。未知归 `unknown`；部分覆盖只确认已命中的同请求和各字段的已知次数下界，不能断言缺席。某类没有题时成功数为 `null`，不是失败。`complete=true` 仅指这个阶段，不能外推到预训练、上层模型或完整系统。
- 主分层依次取首个命中：同请求、同物理初态换指令、同目标与高度换初态、同目标新高度、只在场而未作目标、该阶段从未在场。工作面另计。要检查“见过物体、练过相近动作、没练过这个目标”的候选，还须看 `source_counts` 的 `present / target / height` 以及实际输入是否含可辨识的物体；**在场不等于看见**。只凭这些标记不能宣称视觉零样本。
