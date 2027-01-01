# Clocked contact quartets / 持续物理时钟下的接触四联

[协议与登记](../2027-01-01-codex-436-rua-clocked-contact.md) · [标准策略接口](../../../docs/vla_diag_rua_start.md) · [判据](../codex-410-atlas-contact-count/README.md) · [锁步对照的使用方式](../codex-412-atlas-contact-hybrid-host/README.md)

## 这次没有整组成绩 / Incomplete: transport only

**四个原键均已关闭；不要运行本目录的原策略。** 新协议测试一个固定工程控制器。仅用 `410-04` 两条已验证的双触示教，学习前段技能和 25 拍上提。测试 `410-08` 同名义位置的四条指令。上层按文字委托 12 或 23 个 10 拍动作块，随后自己写入上提动作。两端均不看真实碰触，不是自主规划或视觉理解。

| 请求 | 技能实写拍 | 交还次数 | 下一拍保持 | 首次直控拍 | 上提已发 / 计划 | 等待保持：渲染 / 上层 / 技能 |
|---|---:|---:|---:|---:|---:|---:|
| 黄油，一触 | 120 | 12 | 12 | 139 | 25 / 25 | 28 / 1 / 0 |
| 黄油，两触 | 230 | 23 | 23 | 258 | 21 / 25 | 26 / 0 / 3 |
| 巧克力布丁，一触 | 120 | 12 | 12 | 137 | 25 / 25 | 28 / 0 / 1 |
| 巧克力布丁，两触 | — | — | — | — | — | 首包校验拒绝，未询问策略 |

前三条共 840 个确认，动作与逐拍物理信号经另一进程回放，最小确认余量 14.5902 ms。**47 次归还后，47 次紧接着的一拍都是保持**，并不意味着以后没有接手。没有一次交还落在机器人与物体接触的拍末；这不判断两次交还之间发生了什么。三条各 26 次采样，共采 156 张 RGB，技能侧 94 次图像使用直接复用。87 次保持中 82 次到期时正在渲染/校验，1 次在上层，4 次在技能。这里计的是到期时刻，不是加速潜力。第二条上提只下发 21 拍，不能由此断言机械臂是否真的撤开。

第四条通过初态校验，但首个复合画面承诺不符。记录显示物理线程已产生 4 个状态与 4 行信号，策略调用为零。没有完整动作带、独立回放或分通道差异；**不能判断是哪路图像或分割不一致，更不能把它补成失败**。没有四联总成绩，其他三条不报任务分。公开文件只保留传输收据、承诺和交还时的接触标志。原件核对与状态重放只在本地进行，公开哈希不能替代物理重放。

Read-only, from the repository root. Use the closure reader, **not** `run`, `score` or the success-only publisher:

```sh
python -B -I -S experiments/shared/codex-436-rua-clocked-contact/closure436.py --verify 6590d402151e64de0962692c35b7f338c85d6f5342d81131ce494b530c17c14a
python -B -I -S experiments/shared/codex-436-rua-clocked-contact/test436.py
python -B -I -S experiments/shared/codex-436-rua-clocked-contact/test_closure436.py
```

## How to test a new policy

Use the same trusted `Policy.reset()` / `predict(obs)` workers as the native interface. Both workers consume the same instruction, two RGB images, end-effector position and quaternion, and gripper readings when delegated. Return contiguous normalized `float32[H,7]` OSC actions, or `None` from the upper worker to delegate this block. Pick `1 ≤ H ≤ 20` dividing 280. Use **one** eligible quartet and one mode per registration. Never replay a scored or interrupted request on the other clock. The two modes share the original permanent keys. Each quartet is four requests, not four scenes.

```sh
python -B -I -S scripts/vla_diag_contact_host.py list
python -B -I -S scripts/vla_diag_rua_contact_clock.py freeze --quartet 410-01 --chunk 10 --config CONFIG --upper brain.py --skill motor.py --plan new-plan.json
python -B -I -S scripts/vla_diag_rua_contact_clock.py preflight --plan new-plan.json --pin PIN --upper brain.py --skill motor.py --store PRIVATE
python -B -I scripts/vla_diag_rua_contact_clock.py run --plan new-plan.json --pin PIN --upper brain.py --skill motor.py --store PRIVATE
python -B -I -S scripts/vla_diag_rua_contact_clock.py score --plan new-plan.json --pin PIN --evidence PRIVATE/batch-PIN/evidence.json --seal SEAL
```

- **Only `run` actuates.** Use the [registered Windows environment](../codex-403-atlas-paired-hybrid-host/README.md), Python 3.10.22, MuJoCo 3.4.0, GLFW, no CUDA. Run the timing preflights before reserving a real quartet. Check >11 GiB available RAM three times before starting, then >8 GiB and >20 GiB free storage before each execution and replay. These are CPU simulations, not hardware commands. `preflight` checks identity and unspent keys, not machine performance.
- Replace `CONFIG` with a SHA-256 commitment to the external policy configuration. With one external file you can instead bind the exact bytes using `--asset PATH` on `freeze`, `preflight` and `run`, with `CONFIG` equal to that file's SHA-256. The adapter must load it itself. All other external dependencies must be checked separately. Omit `--skill motor.py` everywhere for direct-only. Do not run untrusted adapters: local processes are not a security sandbox.
- Keep the `PIN` from registration and the `SEAL` from a complete run separately. `PRIVATE` is an existing organizer-controlled directory outside Git, the **same** ledger as your other contact runs. A `STOP` marker there stops later dispatches. All four keys are reserved first. Preserve the batch after any error, including reserved-but-unissued keys. A callback error is unknown, not a failure score or a safe retry. Never upload the private directory, images or actuator streams.
- 280 ticks, 50 ms each. The physics thread freezes the current view pair. Only those frames and matching public signals go to the workers. A missed acceptance point inserts zero motion and preserves the previous gripper command; no free extension. If the host itself misses its physical write/confirmation window the trial is ineligible. Startup and independent no-render replay are outside the loop. `loop_ns` and `drain_ns` distinguish the physical horizon from any trailing work; `ipc_wait_ns` measures worker round trips, **not** extra time to add to the simulation clock. `pending` attributes hold ticks to the active stage, not an exclusive causal effect.
- `card.matrix` is **requested** A once / A twice / B once / B twice × **achieved** those four or none. A release of authority is not proof of successful contact. `returned_touch_ticks` lists hand-backs with robot-object contact, `first_direct` is the actual first upper write, and `next_tick` counts who actually wrote next. `nominal20` only checks object zones. The original strict judge requires correct fingertip contact duration and count, a fully clear gap, object protection and sustained withdrawal. `inclusive` allows only a narrowly bounded incidental brush. Results use a different clock than the native contact panel: never pool them or infer a causal gain from unrelated control runs.
