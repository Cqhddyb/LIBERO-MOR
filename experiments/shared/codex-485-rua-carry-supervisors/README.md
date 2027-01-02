# 两个上层都得 50%，但谁该在什么时候接手？

[自有任务的两文件读者](portable.md) · [原 128 题的复算工具](read485.py) · [原始承诺与限制](../2027-01-02-codex-485-rua-carry-supervisors.md)

**在这组带载交还现场，换成更大的同系列上层没有改变一次选择。** Qwen3-VL-2B-Instruct 和 Qwen3-VL-8B-Instruct 在各自的 128 个输入上均返回 `true`。问“已移动至少 6.5 厘米吗？”会让它们继续；把同一判断改问成“不足 6.5 厘米吗？”就变成了每次补偿。两种问法都过一半，但通过的是互不重叠的两半。

## 即时选择：谁被救回，谁被改坏？

下表对**两模型分别成立**。每一行的分母都是同样的 32 个现场。按各自原始指令、三张图的原字节配对，早先的 2B 回答不重问。救回和误伤都相对“不改动作”；前者只在原本失败的 16 个现场有机会，后者只在原本会成功的 16 个现场有风险。两问分开判，不投票，不选更高分。

| 前视 | 问法 | 选补偿 /32 | 少 2 拍通过 /16 | 少 9 拍通过 /16 | 严格 /32 | 救回 /16 | 误伤 /16 |
|---|---|---:|---:|---:|---:|---:|---:|
| 当前 | 至少 | 0 | 16 | 0 | 16 | 0 | 0 |
| 当前 | 不足 | 32 | 0 | 16 | 16 | 16 | 16 |
| 旧帧 | 至少 | 0 | 16 | 0 | 16 | 0 | 0 |
| 旧帧 | 不足 | 32 | 0 | 16 | 16 | 16 | 16 |

- 两种前视下，各模型同一现场换说法后都 **32/32** 次改变动作，固定说法改变丢拍量则均 **0/16** 次改变。同一指令要在两种丢失量、两种说法下全部做对，两者均为 **0/16**。从 2B 换到 8B、或从新图改成旧图，固定说法都没有新增或损失任何严格通过。
- 旧帧只替换当前前视，仍有当前腕视。原 [481 的独立图像变化工具](../codex-481-rua-camera-age/README.md)对这项替换有反应，严格从 24/32 到 16/32。它用留一起点校准，不是这两个上层的一部分。不能把恒答不掉分解释成鲁棒，或据此断言模型完全不用图像。两选项的[解码约束](../codex-393-rua-order-selector/grammar393.py)允许真和假；接口检查能按指定格式输出两者，不证明理解进度。只有四个起点，不能把结果归因于训练覆盖、架构或模型规模。

## 计入时间后，16/32 还代表上层贡献吗？

| 假设两种回答都等相同时间 | “至少”严格 /32 | “不足”严格 /32 | “不足”救回 / 误伤 | 两问同过的现场 /32 | 两种剂量两问全过 /16 |
|---|---:|---:|---:|---:|---:|
| 0 或 50 ms | 16 | 16 | 16 / 16 | 0 | 0 |
| 100 ms | 16 | 13 | 13 / 16 | 0 | 0 |
| 150–350 ms，每 50 ms 一档 | 16 | 16 | 0 / 0 | 16 | 0 |
| 过期，继续原动作 | 16 | 16 | 0 / 0 | 16 | 0 |

从 100 到 150 ms，“不足”的严格数从 13 升到 16。原因是**不再救得回来，也不再改坏轻度案例**，并非慢一点判断得更好。此时仍可写 5 拍。实测两者则全部过期；按各自往返查表，两问都通过的 16 个现场完全是原技能的结果，不能算上层救回。

| 上层 | 128 次生成合计 | 往返合计（含生成） | 往返 P50 / P95 | ≤50 / ≤100 / ≤350 ms | 计费拍数范围 |
|---|---:|---:|---:|---:|---:|
| 2B | 840.427 s | 840.660 s | 6.550 / 7.057 s | 0 / 0 / 0 | 112–144 |
| 8B | 547.652 s | 558.505 s | 4.329 / 5.071 s | 0 / 0 / 0 | 75–107 |

**不是实时控制排名。** CPU 宿主、传输路径和会话不同，表中时间不能用于比较模型固有速度。288 条实测分支和独立回放均复用已验收记录；本轮新增的是 128 次 8B 判断，不是 128 次仿真。所有报告均 `online_score=null`、`certified=false`。

## What was actually run?

- [Protocol and approvals](../2027-01-02-codex-485-rua-carry-supervisors.md) · [Packet commitments](plan.json) · [Worker release](release.json) · [Projected replies](turns.json) · [Report](report.json).
- The host asked two complementary questions about 6.5 cm of progress in the requested direction. Insufficient progress requests the same eight-tick planar patch. A single observation never gives the worker the loss dose, alternative trajectory, state, judge, clock or answer to another question. A positive `at_least` means **continue**; a positive `less_than` means **patch**. Compare actions, not raw truth values. Both wordings are reported; we do not choose the more favorable one.
- Each of four physical starts supplies four directional instructions. Each request has two degrees of lost planar actuation (2 or 9 ticks), hence **32 points**, not 128 physical trials. Each point has fresh front/front/wrist captures (125/146/146) and one deliberately stale version (125/125/146). The current wrist stays visible. This is a transport fault injection, not a measurement of real cache defects or a license to serve stale images to a live policy. [Same-tick caching](../codex-478-rua-crossed-carry/README.md) and [refusing mislabeled images](../codex-481-rua-camera-age/README.md) are separate host checks.
- The 2B answers are the original [476](../codex-476-rua-carry-compensation/README.md) and [481](../codex-481-rua-camera-age/README.md) receipts. The 8B inputs match all 128 packet bytestrings and use a fixed interleaving. The implementation uses constrained greedy decoding, bfloat16 SDPA, eight CPU threads, seed zero. No tools, demonstrations, unconstrained planning or policy-generated continuous actions in this comparison. Responses are not additional closed-loop episodes.
- The [complete physical table](../codex-484-rua-recovery-clock/README.md) contains 32 × 9 measured continuations. During a wait the skill continues, **not** a pause. Each 50 ms costs one tick, rounded up; only the still-authorized suffix is applied. Zero is an idealized instant. Exactly 350 ms leaves one writable tick; later the fallback is the only option. A writable action need not still be able to help. Clocks include generation inside round trip, never add them. They do not include service startup, controller budget outside the exchange or full-episode simulation. The two CPU hosts and collection sessions differ. Neither model size nor architecture is a randomized factor.

## Reproduce from the repository root

Python 3.10+; the readers run locally with the standard library. No network or GPU. The [independent reader](audit485.py) reconstructs the prompt and capture IDs from the original bindings, rebuilds physical outcomes and checks sets of successes independently of packet order. It also sends the projected answers to both pre-existing **offline** readers. The [portable check](portable485.py) verifies that a new-task user gets the same counts from the standalone reader.

```sh
D=experiments/shared/codex-485-rua-carry-supervisors
python -B -I -S scripts/vla_diag_rua.py example carry-supervisors --text
python -B -I -S "$D/read485.py"
python -B -I -S "$D/audit485.py"
python -B -I -S "$D/portable485.py"
python -B -I -S -m unittest discover -s "$D"
```

## Which input do you have?

**Your own task on a different robot:** [Start with the portable two-file kit](portable.md). It accepts a complete measured branch table on *your* requests and the packet-aligned judgments of two supervisors. It needs neither the private reference images nor our simulator.

**A new actor on the original observations:** a trusted organizer with access to the actual image packets must supply a complete [camera-age ledger](../codex-481-rua-camera-age/README.md). Use that ledger's **two original registration orders**, not the interleaved order of the new 8B worker. The public hashes suffice for auditing published results, not reconstructing images. The candidate is compared to the fixed 2B control. Do not rename another release or submit copied receipts. Actor provenance and timing still require an independent host.

```sh
python -B -I -S scripts/vla_diag_rua.py supervisor-score --ledger answers.json --actor ACTOR_SHA256 --seal LEDGER_SHA256 --text --out comparison.json
```

Read `candidate.views.fresh.strict` at `0` (ideal), `1` through `7`, `8` (no edit), and `observed`. `all_four` counts requests passing **both** wordings on **both** loss levels. `candidate_vs_control` and `old_vs_fresh` give paired gains and losses, not just net change. `model.<wording>.observed_wait.diagnosis.reasons` separates missed rescue, harmful edit, lost opportunity and neither branch working. `clocks` gives nearest-rank P50 and P95, sum, and inclusive 50/100/350 ms coverage for each nested clock. All time-adjusted results are lookups, never a live score. For real Direct or Hybrid execution, use the [adapter guide](../../../docs/vla_diag_rua_start.md).
