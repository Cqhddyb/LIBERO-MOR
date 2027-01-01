# 过程四联离线包：同样的末态，可以对应不同指令

[实验记录](../2027-01-01-codex-440-atlas-process-quartet-kit.md) · [发布单](release.json) · [触碰资格](../codex-410-atlas-contact-count/README.md) · [提举资格](../codex-438-atlas-lift-return/README.md) · [自己接策略](../../../docs/vla_diag_rua_start.md)

**给评测端的可移植工具，不是仿真器。** 无需 GPU、模型、MuJoCo 或第三方 Python 包，可以从 Git 重建、列题、导出各组四份 BDDL 和请求绑定、重判可信宿主记录的完整过程。两种任务分别出严格分和每题实际做成的指令。两组离线示例各自包含四条资格控制和一条静止负控，不是模型成绩。未读取任何原有任务集。

| 操作 | 合格起点 | 指令请求 | 含数量的目标语义 | 去掉数量后 |
|---|---:|---:|---:|---:|
| 指尖触碰一次 / 两次 | 15 | 60 | 8 | 4 |
| 提举 6 / 12 厘米并放回 | 16 | 64 | 8 | 4 |
| 合计 | 31 | 124 | 16 | 8 |

注意两点：

- 只换文字的四题应当成组测；不能拿换题判分冒充额外执行。两个阶段的末端净空基准不同：410 相对两候选物，438 相对三物。测量和判分均按各自原协议。`score` 不验明传感器来源和物理回放；在原宿主运行才能得到这些额外证据。
- [425 去重清点](../codex-425-atlas-process-coverage/README.md)已包括 410，不再加一遍。只加入此次整组通过的 438，累计从 2,312 到 **2,376** 请求，688 到 **704** 起点，526 到 **534** 工作面×物品图，386 到 **394** 具名操作语义，仍是 **6 个工作面**。其中已有连续控制面板与本次合计 63 组、188 条请求的非语言规格在各组内相同（另有 32 对先后互换，不在此 ZIP 内）。这些是不同单位，不是 2,376 个独立任务或房间；本次未增加干扰实例，也不证明超过其他基准。

## 从源码构建及独立检查

从仓库根目录用 Python 3.10+。`--check` 从原件重新生成并比对发布单，`--verify` 另与已保存 ZIP 逐字节比较；不会执行传入压缩包的代码。`--build` 是组织者冻结发布单的单次操作。一般用户用下述命令从**受信任的源码**写出副本（文件必须不存在）。正式 ZIP 为 9 个文件、226,563 字节，SHA-256 `75b18256b3f3689f388032cd1398de93d7cfdc98344fe05b0d2fa3ebce046bda`。

```sh
D=experiments/shared/codex-440-atlas-process-quartet-kit
python -B -I -S "$D/test440.py"
python -B -I -S "$D/bundle440.py" --check
python -B -I -S "$D/bundle440.py" --export process-440.zip
python -B -I -S "$D/bundle440.py" --verify process-440.zip
```

解压经核验的归档后看 `HOWTO.zh.md` 或 `HOWTO.en.md`。快速核验提举样例：

```sh
python -B -I -S vla_diag_process_quartets.py --pin 06edf1c419b3321467245fc7c22af0a3588b90f21f8060e832508feca29ffeef example 438-00 438-00.json bb80b5c48b20531bbc38a8f9ea6ed05973b9f5171849691474679b11b23fa167
```
