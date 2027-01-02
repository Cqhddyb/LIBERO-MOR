# 483 · 回答还能送到，动作还来得及吗？ / When is a takeover still useful?

**同样是 16/32 成功，早到的补偿救回 16 个现场、又改坏 16 个；晚到的补偿仍然改变了所有动作和物理状态，却一条也没救回。** 因此评测有必要同时报交还、剩余权限、实写、物理变化和任务后果。这里实测的是固定技能的动作时间窗，不是上层模型在线完成了这些操作。

在 20 Hz 仿真中，机械臂已举起目标并开始水平搬运。前面丢了 2 拍或 9 拍横向动作，两个候选是继续原技能和追加补偿。交还后只剩 8 拍可改，两种选择使用相同的 280 拍总预算。下表以**不补偿**为逐现场对照；轻缺的 16 条本来都能过，重缺的 16 条本来都没过。两者是同一批 16 条指令，不是 32 个不同任务。

| 响应延迟 | 可写拍数 | 总是补偿：改令 / 物理轨迹有别 | 严格通过 | 救回 / 16 | 损害 / 16 | 按实测进度决定是否补偿 | 按前视工具：新图 / 旧图 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0 拍，即刻（原对照） | 8 | 32 / 32 | 16/32 | 16 | 16 | 32/32 | 24 / 16 |
| 1 拍，50 ms | 7 | 32 / 32 | 16/32 | 16 | 16 | 32/32 | 24 / 16 |
| 4 拍，200 ms | 4 | 32 / 32 | 16/32 | 0 | 0 | 16/32 | 16 / 16 |
| 7 拍，350 ms | 1 | 32 / 32 | 16/32 | 0 | 0 | 16/32 | 16 / 16 |
| 8 拍及以上，授权到期（原继续分支） | 0 | 0 / 0 | 16/32 | 0 | 0 | 16/32 | 16 / 16 |

**为什么 50 ms 和 200 ms 的结果不同？** 目标是沿要求方向到达 65–95 mm 的范围并连续保持至少 20 拍，之后还要归位和释放。全程判据见[关系搬运](../codex-475-atlas-relational-carry/README.md)。

- 缺 9 拍时，等待 1 拍再补的峰值是 72.558–73.924 mm，最长达标 22–23 拍；等 4 拍再补只有 58.466–60.402 mm，全部未达到下限。即使把真实进度交给选择器，改用这个补偿也救不回来。
- 缺 2 拍时，等待 1 拍再补反而过头，峰值 99.754–101.667 mm，最长达标仅 8 拍。等 4 拍后只补一部分，峰值 87.015–87.788 mm，全部连续达标 33 拍。这不是系统应该故意等待的证据。**同一个固定补偿，能否救回取决于此前丢了多少动作。**
- 对每个时间档，原生区域末窗会接受 32/32，总是补偿的过程宽松和严格各为 16/32。各档位用同一批前视工具选择查表。等 1 拍时新鲜前视能救回 12 条、损害 4 条，旧前视则为 16、16；等 4 拍后两边均无严格分数变化。**看不到缓存对总分的影响，不等于缓存没有错拍。**
- 只测了 0、1、4、7 拍和到期回退，不能把 50 ms 称为精确截止时间。实测两个问法共 64 次原 2B CPU 往返需 124–144 拍，全部超过授权；按该等待扣时都是回退的 16/32，实际可写为 0/32。上表时间是受控的延时干预，不是这些回答的实测速率；没有新增推理或在线成绩。

共新增 **96 条实写、96 条独立无图回放**，两遍各 26,880 拍。新增实写累计墙钟 535.132 秒（含相机 26.468 秒），独立回放累计 490.491 秒；不是含启动等开销的批次耗时。`report.json` 规范摘要 `17790005ddea352b636031d72604eb9083f1674da885d233a10bd4eccd94b5d9`。

## What was actually executed?

[Registration and exception log](../2027-01-02-codex-483-rua-useful-takeover.md) · [Original alternatives](../codex-476-rua-carry-compensation/README.md) · [Camera intervention](../codex-481-rua-camera-age/README.md) · [Fixed schedule](plan.json) · [Partial paths](physical.json.gz) · [Per-point results](report.json)

This is a calibration of the **action window**, not a new model or an online benchmark score. Four starts × four instructions × two actuator-loss levels give 32 hand-backs. Each observation contains a front view after 125 ticks, then front and wrist views after 146 ticks. In the old-front control only the second image is replaced by the earlier one. This is an intentional fault, not an alternative way to validate a cache. A production host should reject stale frames.

- The demonstrated motion has 280 commands at 20 Hz. Commands are zero-indexed. At 129, either two or nine planar updates are suppressed. The hand-back is after 146 commands. The grant covers `[146,154)`. The fixed fallback continues the original skill. It does **not** freeze the robot while waiting.
- The immediate proposal replaces XY at 146–153. A delay of `d` drops the first `d` authorized edits, **not** the first `d` fallback actions. Starting at `146+d`, take the matching absolute slots of the proposed stream. Keep all other channels, including the gripper, bit-identical. At 154 the skill owns the stream again. One tick of authority can change the command without completing the task.
- We reuse only the previously sealed immediate and unmodified executions. New paths for delays 1, 4 and 7 use the same initial screen, delivered prefix and three pre-decision exposures. All five paths per point have independent replay receipts. Each path is charged separately in the physical ledger; many different decision rules below may refer to one and the same path. Reuse adds **no** trials. `physical_clocks` covers just the new batch. Camera time is inside wall time; verification is separate. Waiting is injected by the action schedule, not by sleeping or by measuring any particular model on the simulator host.
- An organizer-side path error stopped the original batch **after** the first primary returned and **before** its replay. That first command stream, reset, measurement and captured images were preserved. The [continuation](receive483.py) validated these records before dispatching only the unissued replay and suffix. For this first receipt the primary is evidenced by the sole original initialization directory and closed process, not a contemporaneous pair of PIDs. The replay used a separate worker. No trial was repeated. The [first launcher](physical483.py) is an immutable provenance record with a known path error, not an entry point.

## Interpret the card

`policies.always` asks how applying the remaining portion of a correction changes outcomes relative to the same hand-back with no correction. `strict.both` and `strict.neither` are agreements. `rescue` counts no→yes and `harm` counts yes→no. `rescue_given_failure` divides by all fallback failures and `harm_given_pass` by all fallback passes; a missing opportunity is `null`. `changed_states` compares physical state stream digests, not energy or a distance. The action comparison is byte-exact. `by_loss` splits the always-propose comparison. `forward_um` is peak forward motion along the requested direction; `longest_dwell` is a streak, not a sum. `points` lists the observed lags for each outcome. No interpolation, monotonicity or universal safe deadline is assumed.

`privileged` uses measured progress <65 mm at hand-back. This is **not** an actor input or an oracle for which action will work. `rgb_fresh` and `rgb_old` use a separate, leave-one-start-out RGB change tool. The two entries in `model` reuse the actual 476 fresh question and its complement. `hypothetical` compares these choices at fixed delays. `observed_wait` instead charges each original question's round trip, rounded **up** to a 50 ms tick. Neither is an additional online model run. The time to capture or preprocess inputs outside that round trip is not included in the latter. Never attribute a fallback-only completion to the model reply.

## Reproduce offline

Python 3.10+ standard library, from the repository root. The first command checks all input commitments and both physical judges. The second reconstructs the comparisons by sets and separately audits the tool, timing and interval events. Neither starts a policy, accesses a remote host or replays private commands.

```sh
D=experiments/shared/codex-483-rua-useful-takeover
python -B -I -S scripts/vla_diag_rua.py example partial-patch --text
python -B -I -S "$D/read483.py"
python -B -I -S "$D/audit483.py"
python -B -I -S -m unittest discover -s "$D" -p 'test*483.py'
```

## Check a new submission

For new actions, supply full `T × 7` normalized little-endian float32 streams as raw bytes. Only the first two components may differ, at **every** authorized tick and nowhere else. Omitting `--received` checks a schedule, not delivery. The checker computes a commitment, not a new action file or a success verdict. This offline intervention is for simulation, not real robots.

```sh
python -B -I -S scripts/vla_diag_rua_partial_patch.py fallback.bin proposal.bin \
  --handoff 146 --end 154 --wait-ns 200000000 --received actuator.bin
```

For a new supervisor with authorized access to the **same fresh packets**, use the original [476 response format and order](../codex-476-rua-carry-compensation/README.md#a-different-supervisor). Supply the trusted actor and answer-ledger digests separately. An unmeasured partial edit (lags 2, 3, 5, 6) leaves the entire observed-wait `strict` field null with bounds and the exact unsupported point indices. An expired or deliberately unused edit has a known fallback. Do not drop unsupported points or round to the closest measured path. The public digests cannot reconstruct the original images, authenticate a new model or replace verification of actual actions. For fresh environments use the [Direct / Hybrid host](../../../docs/vla_diag_rua_start.md) instead.

```sh
python -B -I -S scripts/vla_diag_rua.py patch-score --ledger answers.json \
  --actor ACTOR_SHA256 --seal ANSWERS_SHA256 --text --out my-card.json
```
