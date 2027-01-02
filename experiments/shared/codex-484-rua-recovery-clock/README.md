# 484 · 还来得及改令，为什么已经救不回？ / Recovery clock

**带载交还后，有权修改动作的时间，比这条补偿仍能救回任务的时间长。** 在本次 20 Hz 仿真中，等到 350 ms 仍有一拍权限；但对严重丢动作的 16 个现场，等到 150 ms 即没有一个能被这条补偿救回。这里比较的是同一固定技能的两种后续动作，不是要求所有代理都在 100 ms 内回复。

```sh
python -B -I -S scripts/vla_diag_rua.py example recovery-clock --text
```

[第三方计分与独立复算](#reproduce-or-use-your-own-data) · [计划与签收](../2027-01-02-codex-484-rua-recovery-clock.md) · [新增清单](plan.json) · [新增逐拍信号](physical.json.gz) · [完整计分](report.json)

## 先看同一现场，不只看总分

4 个起点、16 条指令。每条指令分别丢 2 或 9 拍水平动作，共 **32 个交还现场**。如果一直不补偿，轻度丢失的 16 条全过，重度丢失的 16 条全败。表中“救回”和“误伤”都相对这个对照。“两选一上限”是在每个现场知道两种后果后挑更好的一种，不是代理成绩。最后一列只改变选择器的前视帧是否新鲜，腕视不变。

| 整拍等待 | 剩余可改拍数 | 总是补偿：严格 /32 | 救回 /16 | 误伤 /16 | 两选一上限 /32 | RGB 工具新图 / 旧图，各 /32 |
|---|---:|---:|---:|---:|---:|---:|
| 0（理想对照） | 8 | 16 | 16 | 16 | 32 | 24 / 16 |
| 50 ms | 7 | 16 | 16 | 16 | 32 | 24 / 16 |
| **100 ms** | **6** | **13** | **13** | **16** | **29** | **21 / 13** |
| 150 ms | 5 | 16 | 0 | 0 | 16 | 16 / 16 |
| 200 ms | 4 | 16 | 0 | 0 | 16 | 16 / 16 |
| 250 ms | 3 | 16 | 0 | 0 | 16 | 16 / 16 |
| 300 ms | 2 | 16 | 0 | 0 | 16 | 16 / 16 |
| 350 ms | 1 | 16 | 0 | 0 | 16 | 16 / 16 |
| 超过 350 ms（不再写入） | 0 | 16 | 0 | 0 | 16 | 16 / 16 |

- **为什么 100 ms 有 3 条救不回来？** 重度丢失时，目标沿指令方向的位移峰值是 68.541–69.974 mm，均进入 65–95 mm 的目标区间。13 条连续达标 20 拍，另 3 条只达标 19 拍。到 150 ms，最长达标仅 0–11 拍。轻度丢失则不同：100 ms 后再补仍过冲至 96.076–97.395 mm，150 ms 再补只有 91.712–92.696 mm，16 条全部恢复通过。总分从 13 升回 16 并不是因为救回了更多重度丢失。
- **同一个 21/32 能指导什么？** 新图工具在 100 ms 时救 9 条、改坏 4 条，严格过 21 条。11 条失败中，4 条本可救但没有补，4 条本应继续却补坏了，3 条这时无论如何选都不通过、立即补则能过。前 8 条可以通过更好的二选一决策解决，后 3 条只换选择器不够。对两种丢拍量都过的指令只有 5/16，不能用单一场景成功率代替。
- **末态与动作变化各漏了什么？** 总是补偿时，每档原生区域末窗都接受 32/32，过程宽松与严格在本组相同。0–7 拍改令与物理变化均为 32/32，但任何单一固定时延下都没有一条指令能在两种丢拍量下同时通过。等 3–7 拍再补，严格成败与不补逐条相同。
- **模型的真实时间另计。** 原 476 的两种问法共 64 次 CPU 往返，折合 124–144 拍，均已过期。两组各 16/32 严格通过都源于继续原技能；16 条失败均属于“立即补本可救，等到回答时来不及”。不能据此推断它会在早到时选对，也不能把成功记到它名下。真实进度分流使用特权状态，与 RGB 工具及模型分列。

本次新增 128 条仿真实写和 128 条独立无图回放，各 35,840 拍。实写合计 686.831 秒（相机 32.697 秒已包含），回放合计 630.295 秒，不含所有进程和核收开销。复用原 160 条，不重复签发。`report.json` 规范摘要 `e946439f0d3b5d8e58f238345f1d29dd6ae3d71492aff9757d429fb7a9a6f133`。

## What this clock measures

This is an **offline, finite two-option calibration**. It is not an online VLA/RUA result, a deployment latency recommendation or a third-party system comparison. No new model was queried. At each hand-back, the same 16 carry requests are exposed to two levels of planar command loss. The 32 hand-backs are paired, not independent tasks; nine alternatives per point do not make 288 independent trials. We extended the support **after** seeing the 483 sparse table.

- Commands are indexed from zero at 20 Hz. From tick 129 we suppress two or nine planar updates. After 146 commands, the upper controller can either continue the skill or replace planar deltas in `[146,154)`. The current skill **keeps running** while waiting. For lag `d`, retain only edits at their original indices `[146+d,154)`; never shift the missed prefix or change the gripper. The horizon stays at 280 ticks.
- `d = ceil(round_trip_ns / 50,000,000)`. Zero is an ideal instantaneous control; positive waits first land at 1. Exactly 350 ms leaves one edit. One nanosecond later no edits are left. We record the full charged lag, even for expiry. This is a discrete control convention, **not** a continuously measured deadline.
- [476](../codex-476-rua-carry-compensation/README.md) supplies 64 immediate/no-edit endpoints. [483](../codex-483-rua-useful-takeover/README.md) supplies 96 paths at lags 1, 4 and 7. [484](../2027-01-02-codex-484-rua-recovery-clock.md) adds only lags 2, 3, 5 and 6. All nine cells at a point use the same starting state, three exposures and pre-decision prefix. The original sibling commands are never reissued. Two judges must agree on the strict, tolerant and nominal criteria defined by [475](../codex-475-atlas-relational-carry/README.md).

### How to interpret a failure

Compare **both** available choices under the same clock. `diagnosis.reachable` counts points where at least one choice would pass, not the score of an actual model. `diagnosis.reasons` partitions all 32 cases. The last two categories are failures of both actions **at reply time**, not evidence of a wrong choice.

| Field | Meaning |
|---|---|
| `passed` | The chosen branch passes. Includes successes of the fallback. |
| `missed_rescue` | Continuing fails; the available edit would have worked. |
| `harmful_edit` | The chosen edit fails where continuing would pass. |
| `lost_opportunity` | Both options now fail; the immediate edit would have worked. Split into still writable and expired. This does not assume that this actor would have picked the immediate edit. |
| `neither_immediate_nor_now` | Neither option works immediately or now. This does not rule out other lags or other skills. |

`reachable = passed + missed_rescue + harmful_edit`. `strict.rescue` and `strict.harm` compare the selected branch to **no edit**. In contrast, `diagnosis.fixed_edit_vs_immediate` compares the available edit (or fallback on expiry) with **always editing immediately**, independent of the actor's choice. `writes_without_flip` counts writes with unchanged strict outcomes, even if the underlying trajectory changed. `requests_both` counts requests passing **both** loss levels. `points` gives exact slots rather than assuming one monotone deadline.

## Reproduce or use your own data

From the repository root, Python 3.10+, standard library only. No model, network or simulator is needed. The main reader checks the input commitments and both judges. The independent reader counts by sets, reconstructs the time slots from the authorized edits and checks the original RGB and response ledgers.

```sh
D=experiments/shared/codex-484-rua-recovery-clock
python -B -I -S scripts/vla_diag_rua.py example recovery-clock --text
python -B -I -S "$D/read484.py"
python -B -I -S "$D/audit484.py"
python -B -I -S -m unittest discover -s "$D"
```

**For any other measured two-choice task**, provide one strict outcome bit for each possible edit lag, in order from 0, then the outcome of continuing. You need a complete panel on the same observation. Do not fill missing values with zeroes. The following **invented** eight-tick example has rescue opportunities at 1, 2 and 5 only. Declining the edit at 100 ms is a missed rescue. Change `--grant-ticks` and `--period-ns` for your own controller. The utility checks shape and time bounds, not provenance or delivery.

```sh
python -B -I -S scripts/vla_diag_rua_recovery_clock.py --pass-by-slot 011001000 --wait-ns 100000000 --choice continue
```

**New supervisor on the original fresh images only:** use the [476 format](../codex-476-rua-carry-compensation/README.md#a-different-supervisor), with a separate actor digest, a complete sealed answer ledger in the registered order, and independently measured integer-nanosecond round trips. Keep the two question wordings separate. `observed_wait` uses the recorded waits; `hypothetical` reuses the same choices at a fixed lag and does not increase the sample size. `clock-score` covers every lag here. The sparse `patch-score` remains unchanged and refuses to score unsupported selected edits. Neither authenticates your actor or measures an online execution. The published digests do not reconstruct private images. To run a new controller in a fresh environment see the [submission guide](../../../docs/vla_diag_rua_start.md).

```sh
python -B -I -S scripts/vla_diag_rua.py clock-score --ledger answers.json \
  --actor ACTOR_SHA256 --seal ANSWERS_SHA256 --text --out clock-card.json
```
