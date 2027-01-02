# 交还时读一帧，能看见整个动作块吗？

[登记与边界](../2027-01-02-codex-491-rua-return-sampling.md) · [原有学习技能](../codex-194-rua-ordered-learned-skills/README.md) · [同前缀直接保持](../codex-196-rua-passive-retention-control/README.md) · [分信号与顺序汇总](summary.json) · [逐块工具](../../../scripts/vla_diag_rua_return_sampling.py)

**在这组 MolmoAct2 双技能执行中，即使每次授权都按时归还，只记录每十拍的最后一拍，仍会完全漏掉 77 段局部失效中的 38 段。** 其中 30 段只持续一两拍，另外 8 段持续 3–9 拍。信号消失一拍可能只是接触条件短暂不成立，不等于模型掉物，更不能把漏检段数换算成少算的失败任务数。

```sh
python -B -I -S scripts/vla_diag_rua.py example return-sampling --text
python -B -I -S scripts/vla_diag_rua.py example return-sampling --out new-sampling-report.json
```

## 看一个具体例子

同一件物品的要求是：目标谓词成立、物品与指定接收器有直接接触、手指未接触该物品。三位事件码分别用 1、2、4 代表这三种**物理观测**（最后一位表示有指触），因此恰好 `3` 才是有效放置。没有按这个口径改写 Core 严格分。

- 原序号 2 的反序执行，第 521–530 拍是 `3333333133`。第 528 拍没有直接接触，但谓词依然为真。第 520 和 530 拍都正常，所有块末都没发现。这条轨迹就是 18 条曾有异常里完全漏掉的那条。
- 原序号 3 的反序执行，第 337 拍首次失效，按块末第一次读到失效已经是第 520 拍。这是**另一段**失效，不可把间隔 183 拍说成同一事件的检测延时。
- 在 22 条第二段里，各有 28 个十拍块，共 616 个，最后 22 个结束时没有剩余执行预算。241 个块里存在失效，但只有 200 个在块末仍可见。漏掉的 41 个里，20 个连上一次归还的末拍也正常。一次失效可能跨块，一块也可能有多段失效，所以 **41 个块和 38 段不是同一个分母**。

## 为什么还要按持续时间分层？

第 280 拍后，第二技能接手，世界仍在演化。对第 281–560 拍的同一条事件流，每 1、2、5、10 拍读一次，分别完全漏掉 0、9、27、38 段。采样均对齐第 280 拍。下表是看到总体漏检后追加的描述性分析。20 Hz 下十拍是 0.5 模拟秒，不是推理耗时。

| 局部失效持续 | 连续段总数 | 恰在首拍采到 | 同段内晚些采到 | 整段漏掉 |
|---|---:|---:|---:|---:|
| 1 拍 | 26 | 2 | 0 | 24 |
| 2 拍 | 8 | 0 | 2 | 6 |
| 3–9 拍 | 25 | 6 | 11 | 8 |
| ≥10 拍 | 18 | 2 | 16 | 0 |
| 合计 | 77 | 10 | 29 | 38 |

末拍等距读数没有漏掉持续至少十拍的整段，这是固定间隔的数学结果，不代表每段开始都能及时发现。这 18 段有 16 段被晚发现。所有分组中没有一段等到第 560 拍才首次采到。正序完全漏掉 23/41 段、反序 15/36 段；反序同时改变首件，不能据此说反序更好。

**实验边界。** 原 11 条指令来自 8 个起点，按两项技能在单独测试时都成功筛选。每条两种顺序都保留，22 次第 280 拍交还前十拍首物均有效。主动臂确有模型输出与授权交还；同前缀的另 22 条直接保持只按相同时间网格读取，不是新增的上层委托。直接保持的 616 块里没有首件失效，故该侧不存在漏检率分母。第二技能及其顺序由宿主给出，不是自主选择。没有改动或重跑轨迹；并未证明原系统只读了末帧、改变采样就会救回任务、或指触是失效原因。分项可重叠，禁止相加。

## 给评测系统接入 / Evaluator integration

A host can keep its existing decision cadence and cache its images separately. Sample the **evaluator's physical events** on each confirmed simulation tick. Never supply privileged events to the evaluated agent. `Block` is a small streaming accumulator per target, not a replacement for the current-trajectory judge. Instantiate it at each block start. It refuses to close a partial block.

```python
from scripts.vla_diag_rua_return_sampling import Block, pack10, unpack10

codes = '3333333133'  # example, replace with the ten confirmed observations in order
block = Block()
for code in codes:
    block.push(code)
assert block.finish()['invalid'] == {'count': 1, 'first': 8, 'last': False}
assert unpack10(pack10(codes)) == codes
```

The summary recovers affected blocks, total affected ticks, first offset and final flag. It cannot recover the sequence of multiple failures. If the full order matters, `pack10` stores ten three-bit codes per target in **four bytes**, earliest in the least significant three bits, little endian, upper two bits reserved zero. It is lossless for these codes, **not** the full simulator state. Both sets of 616 blocks round-trip (2,464 bytes per side, one tracked object). Bind the data to your existing episode, target, time and integrity envelope separately. Missing measurements must not be encoded as zero. These numbers exclude all metadata; no camera, network speedup or online alert is claimed.

To use the [195 external format](../codex-195-rua-retention-interface/README.md) with independently fixed plan and complete pairs, copy the two scripts `vla_diag_rua_return_sampling.py` and `vla_diag_rua_retention.py` together. The ten-step grid alone does not prove that a third-party host returned authority then. Validate its own writer receipts separately. The first target follows the executed order. If its ten-step window before the hand-back was not valid, the arm is excluded from retention opportunities, not scored as a non-event.

```sh
# Existing plan.json and returns.json in YOUR_DIRECTORY, registered beforehand
python -B -I -S scripts/vla_diag_rua_return_sampling.py YOUR_DIRECTORY --pin YOUR_PLAN_SHA256
# Source checkout: independent set check and synthetic boundaries
D=experiments/shared/codex-491-rua-return-sampling
python -B -I -S "$D/check491.py"
python -B -I -S -m unittest discover -s "$D"
# Optional deeper check against the original validators (NumPy and Pillow)
python -B -I "$D/check491.py" --original
```

The CLI report adds `duration_by_order` to the initial counts. `first_seen_lag_by_path` can include multiple missed runs; `delay_in_seen_runs` compares times within the **same** run. The bundle checks existing recorded events and commitments only. For simultaneous goal completion rather than first-object retention use [the moving-trajectory judge](../codex-490-rua-path-judge/README.md).
