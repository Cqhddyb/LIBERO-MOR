# Reciprocal verdicts · 做成了哪条指令？

只看两个物体最终是否对齐，可能把推错对象也算成功。该读者从[三轨卡](../codex-375-rua-visual-triad-card/README.md)同一份完整收据出发，将每条实际轨迹按两个相反角色各判一次。反判不算新增执行，`reverse` 表示满足**另一条任务**的严格条件，并不是原裁判打错了分。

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
