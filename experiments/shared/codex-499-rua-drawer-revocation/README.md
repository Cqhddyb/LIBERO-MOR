# 已交还，是否还在执行原来的动作？ / Canceled commands at the receiver

**同在第 148 拍开始直写，8→4 cm 改令却从 6/6 变成 0/6。** 上层发出撤权、小脑返回确认、执行器停止消耗小脑队列、上层真正写入新命令，是四件事。记录后三者不能只用上层的一个时间戳。

[登记与结果](../2027-01-02-codex-499-rua-drawer-revocation.md) · [原成对任务与裁判](../codex-498-atlas-drawer-excursion/README.md) · [先导 10 局](pilot.json.gz) · [后段 50 局](rest.json.gz) · [独立复算](audit499.py) · [自己的接收端](#audit-a-receiver-you-control--导入自己的交还窗口)

## 复核公开实验（Python 3.10+，只用标准库）

```sh
python -B -I -S scripts/vla_diag_rua.py example revocation --text
python -B -I -S scripts/vla_diag_rua.py example revocation --out new-report.json
python -B -I -S experiments/shared/codex-499-rua-drawer-revocation/audit499.py new-report.json
```

6 个合格起点 × 两个改令方向 × 以下 5 种处理。每局 20 Hz、280 拍，起点相同的每个方向共享前 127 拍的实写、状态和接触。第 127 拍结束时上层更改行程要求，同时撤销原技能。观察到第 148 拍，覆盖旧队列的全部 20 拍及随后一拍。实际接管后根据当前手端位置重新插值，仍在第 157 拍到目标，全部动作时间不变。判据对最终指令检查**整个过程**，越过峰值上限后即使返回也不能抹掉这次越界。

| 接收端处理 | 首次新直写拍 | 4→8 严格 | 8→4 严格 | 两方向均过 | 已在直写前越界 | 仅看复原末窗 |
|---|---:|---:|---:|---:|---:|---:|
| 立即撤销并直写 | 128 | 0/6 | 6/6 | 0/6 | 0/12 | 12/12 |
| 清空，保持 10 拍 | 138 | 0/6 | 6/6 | 0/6 | 0/12 | 11/12 |
| 继续旧动作 10 拍 | 138 | 0/6 | 6/6 | 0/6 | 0/12 | 12/12 |
| 清空，保持 20 拍 | 148 | 0/6 | 6/6 | 0/6 | 0/12 | 11/12 |
| 继续旧动作 20 拍 | 148 | 0/6 | 0/6 | 0/6 | 6/12 | 11/12 |

- **交还合规与得分分开。** 60/60 回执准时，刻意在 24 局保留了旧动作共 360 拍。10 拍违规没有改变严格成功数，但仍是越权。在 8→4 cm 的 20 拍对照里，保持组在新直写前推进了 34.446–34.616 mm；旧写组为 62.826–63.086 mm，6 次都在第 140 拍超过 52 mm。两组都复原，得分差别发生在接管前。
- **不要把所有失败都判给接口。** 4→8 cm 即使立即直写，峰值与停留过关，接触期间的净推入仅 62.444–67.849 mm，不足 68 mm。这个后续控制器并不保证接管成功。原来不改令的 12 条主动控制仅重判：原题 12/12，反题 0/12，不算新执行。
- **只证明受控效应。** 这是脚本上层、固定技能及特权反馈控制的 MuJoCo 实测，非学习模型排名、非真实系统违规率、非实机安全认证；等待拍为注入，不是实测推理时延。全部 60 条经过独立无图回放。复算器检查发布的命令承诺、来源窗口、信号、门槛和成对计数，不在本地重演物理。原生下层抽屉守卫收 60/60，顶层复原末窗收 57/60，严格与低影响均为 24/60。

## Audit a receiver you control / 导入自己的交还窗口

The check accepts a **single** revoked skill and its time-indexed pending buffer. Use the actual receiver after a successful write, not a planner log. It is independent of drawer scenes and of the numeric action representation. It does not authenticate a device or prove causation. Your producer must preserve metadata through the final write boundary. Do not infer an owner from equal numeric values.

```sh
python -B -I -S scripts/vla_diag_rua.py revocation-audit window.json --sha256 SAVED_FILE_SHA256
```

同一个文件也可用仅依赖标准库的 `scripts/vla_diag_rua_revocation.py window.json --sha256 SAVED_FILE_SHA256` 单独复核，不需要导入其他脚本。`--sha256` 是**原文件字节**（包括实际换行）的 SHA-256；在接收端封口时独立保存，不能把哈希一致当作硬件认证。

| JSON field | What to record |
|---|---|
| `version` | `rua-revocation-window-v1` |
| `after` | Last completed tick at cancellation. The next tick is already outside the grant. |
| `ack_after` | Last completed tick when the acknowledgment was received. An on-time ACK has `ack_after == after`. |
| `stop` | Last tick in this complete window. Include at least one tick beyond the buffered tail. |
| `old_epoch` | Nonnegative integer identifying the revoked grant. Direct writes use the next integer. |
| `pending` | SHA-256 of each originally queued action, lower-case hex, ordered by scheduled execution tick starting at `after + 1`. Hash the same bytes at both ends. |
| `received` | Every committed tick from `after + 1` to `stop` inclusive, exactly once in order: `[tick, writer, epoch, action_sha256]`. `skill` uses the old epoch and must match its original slot; `hold` uses null, `direct` the new epoch. |

`stale_ticks` 报撤权后全部旧写，`stale_after_ack` 只数回执后旧写，`stale_after_first_direct` 检查已经有新写之后又混入旧写。`gap_ticks` 为首个新直写之前的拍数；没观测到新直写时是 null，不当作零等待。`observed_clean_handoff` 只表示**这个窗口里**回执准时、没有旧写且看到了新直写，不等于任务成功。保持拍不记旧写，但仍算真实预算。原命令在另一拍被重新排队、来源不明或字节被改动，均拒绝归类为已验证的旧缓冲泄漏。两个以上技能、再次委托、无确认、缺失终端记录等情形不适用。外部文件只核标签、时序和承诺；本实验另核原始保持动作、原始发送带及实际作用端的字节。

This minimal synthetic example has an on-time ACK, one obsolete write, then direct control. It deliberately uses the **same action bytes** for both owners:

```python
from hashlib import sha256
from pathlib import Path
import json

command = sha256(b'example wire bytes').hexdigest()
window = dict(version='rua-revocation-window-v1', after=8, ack_after=8, stop=10,
              old_epoch=5, pending=[command],
              received=[[9, 'skill', 5, command], [10, 'direct', 6, command]])
raw = json.dumps(window, sort_keys=True).encode('ascii')
with Path('window.json').open('xb') as f:
    f.write(raw)
print(sha256(raw).hexdigest())
```
