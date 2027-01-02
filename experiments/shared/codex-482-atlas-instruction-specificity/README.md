# Does a successful placement distinguish two instructions?

[Study log](../2027-01-02-codex-482-atlas-instruction-specificity.md) · [Score your logs](../../../scripts/vla_diag_atlas_specificity.py) · [Counts and matrices](card.json) · [Original outcome panel](../codex-278-atlas-outcome-coverage/README.md)

**同样的成功率不一定意味着同样的指令响应。** 一张桌上有两件物品、一个盘子和一个容器。假设甲总选第一件物品但会按指令选目的地，乙会选对物品但总放盘子。两者在四条指令上都是 2/4；甲能做对一对换目的地的指令，乙能做对一对换物的指令。换另一维时，两者都没有这样的证据。这个例子是[合成测试](test482.py)，下表才是原生模型的实测记录。

## 先看成功，再问哪种改变两边都能做对

| 逐条与配对判读 | MolmoAct2 | TBD-VLA |
|---|---:|---:|
| 原指令末窗严格成功 | 176/820 (21.5%) | 79/820 (9.6%) |
| 同一起点、同一目的地，换物体，两边均严格且排除对方 | 12/410 | 2/410 |
| 同一起点、同一物体，换目的地，两边均严格且排除对方 | 44/410 | 9/410 |
| 换物体，至少一边未严格满足这两条中的任何一条 | 371/410 | 401/410 |
| 换目的地，至少一边未严格满足这两条中的任何一条 | 347/410 | 393/410 |

- 每个起点有四条**分别执行**的指令。每轴有两对，两个轴复用同样的四次执行。每对先看这两条要求：一侧无解就是 `unresolved`；否则一侧同时符合两条就是 `multiple`；其余才是跟随、反向、固定左、固定右。左指 A 或盘子，右指 B 或另一容器，不是相机左右。对每一边另查其余两条，表中所有双向通过都只符合自己的要求。无解不等于忽略语言。
- 换目的地时，两边都能唯一判定的只有 63、17 对。除 44、9 对跟随外，剩下 **19、8 对均落在非盘容器**，没有固定盘子或反向的对。换物时 39、9 对可判定，其中 27、7 对都落在同一物体上。只报 44/63 或 9/17 会隐藏大量机会缺失。区分度、物体操作难度、接收器几何和后端差异没有被单独操纵，不能据此判定语言理解或模型架构。
- 仅在 [298 同配置子集](../codex-298-atlas-partner-triangle/README.md)（四工作面中 153 个起点）复核，换物与换目的地分别为 **11 vs 36 / 306**、**2 vs 9 / 306**。这是子集，不是第二次验证集。两个模型的运行配置彼此不同。

## 同一次执行，四个标签

| 末十拍判据 | MolmoAct2 | TBD-VLA |
|---|---:|---:|
| 原要求 | 176/820 | 79/820 |
| 只替换物体 | 51/820 | 27/820 |
| 只替换目的地 | 43/820 | 25/820 |
| 两者都替换 | 28/820 | 5/820 |
| 起点内均匀置换四个标签的期望，含原配对 | 298/3,280 (9.1%) | 136/3,280 (4.1%) |

`strict_matrix` 按 `ap, ar, bp, br` 排列，行为实发指令，列为重判要求。`p` 是盘子，`r` 是篮子或木托盘。每列取[原末十拍的谓词位](../../../scripts/vla_diag_atlas_session.py)，同时要求所有监测对象没有手指接触。高位另表示物体直接碰到接收器；十拍均为 `3` 的 `supported` **另计**，既不能证明放手，也不是严格的必要条件。原表保留严格、低影响、首次确认和后续 20 拍的原始语义，不由末窗推断早期事件。

四个标签可同时得分。置换期望是对每起点 24 种标签排列取平均，等于四个计数之和除以四倍请求数，不是 3,280 次试验，也不是一个实跑的无语言模型。它只问当时做出的动作与标签是否相符，不预测模型改读另一句话会做什么。真正改指令要看上面的实测配对。

## 未通过原严格判据，发生了什么？

| 互斥终局 | MolmoAct2 / 644 | TBD-VLA / 741 |
|---|---:|---:|
| 唯一符合另一要求：物体不同 / 目的地不同 / 均不同 | 51 / 42 / 27 | 27 / 25 / 5 |
| 符合多条其他要求 | 1 | 0 |
| 至少一个十拍谓词成立，但仍有末窗手指接触 | 59 | 56 |
| 四种谓词均未保持十拍 | 464 | 628 |

**曾经通过又失守的 15 和 34 条，没有一条以另一条指令的严格成功结束。** 其中 13 和 25 条有至少一个十拍谓词且有手指接触，其余 2 和 9 条没有任何十拍谓词。前者并不保证保持的是所需谓词、也不说明手指触碰就是唯一原因。先拆开错放和失守，再用[全程接触审计](../codex-348-atlas-repeat-paths/contact.md)检查影响。不要把所有未通过都归为语言错误。

## Recount the example or score a new native policy

Python 3.10+ standard library, from a trusted source checkout. No network, simulator or GPU. The first command validates the archived example. The second uses a separate bit-mask reader, the complement of the excluded profile list and all 24 permutations per start. Neither replays actions.

```sh
D=experiments/shared/codex-482-atlas-instruction-specificity
python -B -I -S "$D/archive482.py"
python -B -I -S "$D/audit482.py"
python -B -I -S "$D/test482.py"
```

For your own Atlas native run, precommit the [outcome plan and all request IDs](../codex-278-atlas-outcome-coverage/README.md) for one or more policies. Include all four single assignments per registered start, with the original instruction, 280 ticks at 20 Hz, same verified reset and two starting images. Bind and verify the complete event log including any joint assignments. Supply an array of the original single-placement `result` receipts, **not** the enclosing shard, as in the [process reader](../codex-348-atlas-repeat-paths/README.md). Provide one per policy and single request, including failures. Do not supply dual rows in that array. Keep judge labels, scene keys and all event fields out of the policy input.

```sh
python -B -I -S scripts/vla_diag_atlas_specificity.py plan.json.gz events.json.gz trials.json.gz \
  --plan-pin "$DESIGN_SHA256" --events-pin "$VERIFIED_EVENTS_SHA256" --out specificity.json
```

The checker regenerates the scene, prompt and assignment, verifies raw and replay commitments, timing and event consistency, and rejects incomplete groups. A conditional fraction with no resolved pairs has `rate: null`. Keep the unconditional counts. The example also includes the historical profile sensitivity analysis, not an automatic filter on new policies. The matched logs contain 1,494 requests per policy; 674 joint requests per policy and 24 unmatched early single controls are not in this comparison. There are **205 starts, six work surfaces and 30 grounded single goals**, not 820 independent tasks. Hashes alone cannot authenticate a policy, witness a simulation or establish training exposure. No Core or Pace denominator changes.
