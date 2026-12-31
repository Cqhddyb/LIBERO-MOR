# Reciprocal verdicts · 做成了哪条指令？

只看两个物体最终是否对齐，可能把推错对象也算成功。该读者从[三轨卡](../codex-375-rua-visual-triad-card/README.md)同一份完整收据出发，将每条实际轨迹按两个相反角色各判一次。反判不算新增执行，`reverse` 表示满足**另一条任务**的严格条件，并不是原裁判打错了分。

## 已核对样例 · 相同的几何通过率，能掩盖多大的指令差异？

**Direct 与 Hybrid 都在 8/16 个起点上把两道题的物体都对齐了。但真正按两条指令分别推对对象的，前者只有 1/16，后者是 5/16。** 例如复位 2，A 是黄油，B 是黑碗。直控两局分别收到“推黄油”和“推黑碗”，两次都把黑碗推到对齐（BB）；另两种控制均分别完成了指定任务（AB）。这是同一对实测轨迹换判据的差别，不是给模型补考。

| 口径 | Direct | Skill | Hybrid |
|---|---:|---:|---:|
| 末窗仅看物体对齐 / 32 | 18 | 31 | 22 |
| 严格完成指定角色 / 32 | 11 | 28 | 19 |
| 严格完成了相反任务 / 32 | 7 | 3 | 3 |
| 已对齐但没有任何严格角色 / 32 | 0 | 0 | 0 |
| 末窗未对齐 / 32 | 14 | 1 | 10 |
| 至少一道指令正确 / 16 | 10 | 15 | 14 |
| 两道均对齐 / 16 | 8 | 15 | 8 |
| 两次做成同一对象 AA 或 BB / 16 | 7 | 2 | 3 |
| 两道指令均正确 AB / 16 | 1 | 13 | 5 |

各组换指令后 16/16 个起点的实写命令都改变了，但命令不同不保证最后移动的对象不同。直控 → Hybrid，新增双向通过的复位为 2、6、7、14，没有原先双向成功的复位失守。Skill → Hybrid 则有 8 个复位失去双向成功。此为已见首批汇总后的描述性分析，不能作为未见任务预测，也不能仅凭同物体结果推断模型无视指令。

[逐复位对照](evidence/resets.csv) · [角色统计及全部迁移矩阵](evidence/roles.json) · [原始对照](../codex-374-rua-visual-triad/README.md)

```sh
python -B -I -S scripts/vla_diag_rua_reciprocal_verdicts.py --example --verify experiments/shared/codex-376-rua-reciprocal-verdicts/evidence
```

## New host

Run from a trusted checkout, standard library, Python 3.10+. Use your original 375 `--ledger`, `--plan` and `--seal`; the report alone is not an admissible input. No model, simulator or network required. `--out` creates a new directory; `--verify` compares existing files. To test with fake outcomes, first create `toy.json` per the [375 guide](../codex-375-rua-visual-triad-card/README.md).

```sh
python -B -I -S experiments/shared/codex-376-rua-reciprocal-verdicts/test376.py
python -B -I -S scripts/vla_diag_rua_reciprocal_verdicts.py --ledger toy.json --plan ae3a4835ce322db50d32be85b76b414484dd39ff1bace62a820e408e6b679dea --seal b849918a6d112b365def9f3d382a9f8ec57b64c362486ea6560e689058848c98 --out toy-roles
```

## Read the output

- `resets.csv` has one row per reset. A and B are **object names at that reset**, not visual quadrants. First ask for A, then for B. `AB` means both correct. `BA` means both reversed. `AA` or `BB` means the same object was successfully moved twice, not necessarily with identical actions. `-` means neither strict role was satisfied. `A-` and `-B` contain one correct answer; `B-` and `-A` contain none.
- `roles.json` separates `requested`, `reverse`, `aligned_only` (aligned for the final 20 ticks but neither strict role), and `unaligned`. These four counts partition 32 executions per mode. `geometric_excess` is the gap between alignment alone and the original strict verdict, **not** the low-impact rate. `codes` partitions 16 resets. For each comparison, `pairs` gives both transition matrices, with rows for the source, columns for the destination and all zero cells retained. `gained_both` and `lost_both` identify actual reset indices. `by_surface` repeats this audit for each workspace.
- Swapping the request must preserve the physical starting state and front image. Identical applied command bytes require identical states, signals, public feedback and raw measurement commitments. A changed command or a repeated object does not by itself establish understanding, its absence, or a training/architecture cause. This is a post-hoc diagnostic, not a new benchmark score or a deployment claim.
