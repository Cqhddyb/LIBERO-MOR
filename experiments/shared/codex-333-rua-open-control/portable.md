# Try continuous control and delegation on the same inputs

**中文接入**：核实外部发布的 ZIP 哈希，解压到空目录。下面三条命令只需要 Python 3.10+ 和 NumPy，不装模拟器、模型或完整仓库。先检查合成样例，再将 `example333.py` 的两个回调换成自己的可信适配器，在新的试验目录运行。四臂每次都问两方，只有一方能写入。测试覆盖直控、全委托、每 20 拍选一次，以及在委托 10 拍后允许收回下一段。不要让第三方进程拿到 `step`、宿主对象、任务编号或裁判。示例时钟是人工的；`score=null` 不是零分。本包不能证明模型成功、真实速度或物理等价。

## Reproduce the interface check

Run in the extracted root. Use a new file for `example.json`. These are **synthetic** inputs, actors, steps and times. The sample uses deliberately identical command bytes at the start of each pair of proposals.

```sh
python -B -I -m unittest discover -s experiments/shared/codex-333-rua-open-control
python -B -I experiments/shared/codex-333-rua-open-control/example333.py --out example.json
python -B -I scripts/vla_diag_rua_open_control.py example.json --plan 4dd2539228e941010ca1c9df5521ea1bcd818f7d2144d0f035c3751d83317bba --seal 4f6c488784adb6cd0858da6257c82abf9bd27b187d36cd98b2891799705da8cb
```

At tick 10, the **writer** first differs between `hybrid` and `takeover`. The first **command** difference is tick 13, counting from zero. The wrist view depends on the previous command, so later actions may differ even after the writer is the same again. The reader checks input and proposal equality through the last query made from identical action histories. It does not require pictures to match after a different action.

## Connect a trusted host

Use `example333.py` as the calling pattern, not as a controller. Pin `plan(index, start, text, upper_id, skill_id)` with `pin` before looking at results. Use 64 lowercase hex SHA-256 digests for the exact physical start (including environment, scene and reset) and both complete actor profiles (including preprocessing and code). The instruction itself is not in the receipt. Keep a separate organizer registry of unique requests. Each request uses a rotated sequence of all four arms from `order(index)`.

1. Reserve the run before reset. Recreate and independently verify the same physical start and reset both workers for each arm. `execute` exclusively creates an additional `.spent` marker before the first proposal. Keep those markers in the **same persistent store** for this evaluation; even a worker failure spends the arm. Ordinal changes alone cannot unlock a key. The example uses temporary stores only for fictional sessions.
2. Supply the initial observation and a trusted `step(float32[7])` advancing exactly one tick without modifying its argument. Return fresh `robot0_eef_pos`, `robot0_eef_quat` (xyzw), `robot0_gripper_qpos` as finite float arrays of sizes 3, 4, 2. Provide `agentview_image` and `robot0_eye_in_hand_image` RGB8 at tick 0 and every 10 ticks through 270. The adapter keeps the measured world position and original camera order. Do not reuse an earlier image. The host must independently record actual rendering and actuation; a submitted command alone does not prove it moved the robot.
3. The two callbacks receive the **same** immutable `Packet`: text, two 256×256×3 RGB8 buffers, and 9 little-endian float32 measurements. `p.arrays()` returns read-only views. Return `(p.digest(), delegate_bool, direct_actions)` and `(p.digest(), skill_actions)` respectively. Each array must be exactly `float32[10,7]`, normalized to [-1,1] including the gripper. Both proposals are mandatory even when masked. Preserve the actual message identity at the process boundary. The digest binds contents, not request freshness. Isolate asynchronous or untrusted code outside the evaluator, enforce per-request correlation, cancellation, memory and wall limits there, and pass only the permitted fields; Python callbacks are not a sandbox.
4. Save the private returned tape for independent replay. Assemble `dict(registration=reg, arms=records)` in scheduled order from the public receipts. Record `pin(reg)` and `pin(document)` independently at enrollment and collection. Give the reader these trusted values, **not** the fixture values or digests recomputed from a submission you are checking. On `Interrupted`, preserve `exc.record`. `executed=None` means physical execution is uncertain even if earlier ticks were acknowledged. Never reissue an uncertain action or call a missing receipt a failure score.

## Interpret the comparison

Each 20-tick window has two fresh proposals per actor: one at opening and one halfway through. The single selected writer gets only 10 ticks at a time.

| Arm | Opening | Midpoint |
|---|---|---|
| `direct` | Direct | Direct |
| `fixed` | Skill | Skill |
| `hybrid` | Upper proposal chooses | Keep opening writer, use its fresh actions |
| `takeover` | Upper proposal chooses | May reclaim a delegated next block, never interrupt an already submitted action |

A midpoint change from direct to skill waits until the next opening. `proposed_skill_to_direct` counts requests implied by the two proposals, even when masked. `accepted_takeovers` counts actual permission changes; only `takeovers_with_distinct_commands` selected different actions from the alternative on that observation. None is a rescue count. Physical outcomes require a separate judge using the user's goal, matched resets and independent replay. A successful hand-back can return control with no ticks remaining.

Each completed arm uses 28 upper and 28 skill calls, 280 ticks at 20 Hz lockstep, and one 120 s wall limit. Calls, packet preparation and dispatch sit **inside** control wall time. `wait_inside_wall_ns` is the sum of both call intervals, not an additional charge. Initial reset, startup and post-run replay are outside; rendering in `step` is inside dispatch. A synchronous callback cannot preempt a hung worker. The reader checks the ledger, not hardware, physical states, model weights, or a deployment in which only the selected agent would run.
