# 改道救回 12 次，却把 25 次原本的成功改成失败

[诊断卡](report/report.html) · [逐问 CSV](report/requests.csv) · [按复位和条件统计的 JSON](report/card.json) · [公开工具](../../../scripts/vla_diag_rua_route_consequences.py) · [分析登记](../2027-01-01-codex-386-rua-route-consequences.md)

**这是一项事后查表，不是 2B 在线机器人实测。** 每个物理起点、接近方向和变动下，[固定小脑](../codex-378-rua-midreach-relocation/README.md)都已经实跑了保持和改道两条路线。两者在第 16 拍之前完全相同。把 [Qwen3-VL-2B-Instruct 的受限工具选择](../codex-385-rua-schema-constrained/README.md)接到同一前缀，问它选中了哪条已知路线。小脑已知初始几何。当手正在向另一件物体伸去时，虽然可以判断模型答对没有，却不能拿这条轨迹替它执行新指令。

## 为什么要同时报救回和改坏？

只看移动目标的 16 格，选中严格通过路线的次数由 4 增至 15。其余 32 格本来全部能过，误改道后只剩 8 格。**相对全保持，净变化为 12 − 25 = −13 格**。不是看见物体移动就应改变动作，也不能仅凭动作改变就判定主动恢复。

| 普通图文 | 全保持严格通过 | 只有改道能过，选了改道 | 只有保持能过，却改了道 | 选中严格通过 | 净变化 |
|---|---:|---:|---:|---:|---:|
| 移动目标 | 4/16 | 12/12 | 1/1 | 15/16 | +11 |
| 只移动参照物 | 16/16 | — | 12/13 | 4/16 | −12 |
| 没有移动 | 16/16 | — | 12/13 | 4/16 | −12 |
| 合计 | 36/48 | 12/12 | 25/27 | 23/48 | −13 |

- 分母按独立裁判给出的两路结果确定：12 格只改道能过、27 格只保持能过、9 格两路都过、0 格都失败。双过不算救回。全改道过 21 格，按目标移动规则过 47 格，事后挑成功分支过 48 格。并非所有工具都需要改道才能修复；[复位 11 的黑碗](../codex-378-rua-midreach-relocation/README.md)按规则改道后对得更齐，反而违反高度和倾角限制。
- 普通组按规则选对但严格未过 1 格，按规则选错却严格通过 6 格。8 个复位中 7 个净减少，1 个持平。低影响和严格通过均为 23 格。本次二者同数，不意味着可以合并裁判。
- 特权组另得一行移动事实，也选中 23/48 条严格通过路线；相对普通组 1 格由败转胜、1 格由胜转败、22 格都通过、24 格都未过。**同数不代表相同的行为。** 不将两种权限相加，不推断架构、训练或提示词的独立作用。
- 两组各保留完整 96 问，分别只有 48 问匹配实跑路线。完整问答的移动双问均对分别是 1/32、0/32，静止均为 0/16。对应 [381 无语言反例](../codex-381-rua-visual-exposure/README.md)及 [382 同图协议](../codex-382-rua-same-view-intent/README.md)。8 个复位有重复测量，不是 192 次独立物理实验。在线物理结果与末帧声明在[独立协议](../codex-380-rua-midreach-card/README.md)中报告。

## Verify or bring an independently sealed participant

From the repository root, Python 3.10+ standard library, no weights, simulators or GPU:

```sh
D=experiments/shared/codex-386-rua-route-consequences
python -B -I -S scripts/vla_diag_rua_route_consequences.py --example --verify "$D/report"
python -B -I -S -m unittest discover -s "$D"
```

Expected canonical SHA-256 `cfab02a96407cfc7802bf21609ebbc0154485ee66d70078e637e99b38657597a`. Use the [same-view host](../codex-382-rua-same-view-intent/README.md) for a new participant. Keep both organizer pins independently; never accept participant-supplied success bits. No new image, simulator or tool call occurs during grading.

```sh
python -B -I -S scripts/vla_diag_rua_route_consequences.py --ledger "$LEDGER" --plan "$PLAN" --seal "$SEAL" --out my-route-card
```

The scorer checks all 192 receipts and both physical continuations. `scope=opposite_intent` keeps the decision and timing, with **blank** route outcomes. `scope=matched` uses only the original reset, direction, event, source key and paired frame hashes. An invalid tool yields `unselected`, no substituted branch and no net score for the affected group. Missing receipts reject the entire ledger. Neither branch lookup nor question round-trip times establish real-time control performance.
