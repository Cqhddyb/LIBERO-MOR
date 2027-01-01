# Three-host 20 Hz preflight / 三路并发，延迟究竟发生在哪一层？

**人工滑块，不是机械臂任务或模型评测。** 三个实例各保持 4 拍。若只看总数，三种问题无法区分。检查每次到期时哪个环节还在进行，才能找到该优化相机、上层还是技能。

| 首次人工等待位置 | 首包渲染 ms | 首包上层 ms | 首包技能 ms | 保持拍：渲染 / 上层 / 技能 | 交集内完整确认 |
|---|---:|---:|---:|---:|---:|
| 渲染 | 209.092 | 1.009 | 1.551 | 4 / 0 / 0 | 280 |
| 上层 | 63.897 | 141.260 | 1.464 | 1 / 3 / 0 | 278 |
| 技能 | 65.312 | 1.006 | 141.986 | 1 / 0 / 3 | 278 |

首轮各在指定位置人为等待至少 140 ms。表中取各外层区间，含对应注入，**不**把渲染成本都当成读图本身，亦不把等待归为模型推理。物理服务都在本拍的 50 ms 窗内完成。并发交集 13.9497876 s 是三路各自首次写入至末次确认的交集，不是三者之和或进程存活时间。每路 14 次观测，直控 76、技能 200、等待保持 4，最后动作块均按剩余预算截短。30 次技能交还后 12 次下一拍直控、18 次再委托：**交还权限不等于上层实际控了一拍。**

## Verify or run

Read-only on Python 3.10+ from the repository root. No simulator or third-party dependencies:

```sh
python -B -I -S scripts/vla_diag_rua_parallel_clock.py --verify experiments/shared/codex-435-rua-parallel-clock/parallel.json f540d5afd32740edf217d9fba7d25df5107a535e9aace23d2d3677a3a8b360ad
python -B -I -S experiments/shared/codex-435-rua-parallel-clock/test435.py
```

To check a **new** Windows host, use the registered Python 3.10.22 environment, MuJoCo 3.4.0, NumPy 1.24.3 and GLFW. Leave >8 GiB system memory free. This launches only the built-in artificial fixture, not a submitted adapter or benchmark task. Use a fresh path and keep the printed seal. A nonzero exit is not a score. Do not discard failures or rerun a scored task.

```sh
python -B -I scripts/vla_diag_rua_parallel_clock.py --new my-three-hosts.json
python -B -I -S scripts/vla_diag_rua_parallel_clock.py --verify my-three-hosts.json PIN
```

- The three sliders share one instruction and initial proprioception. They differ in colour. Each has a separate simulation, upper and skill process. A barrier releases all three after initialization. Each worker acknowledges its full input. Each command block encodes the received packet and role; the host checks all seven float32 fields, even though the artificial motor consumes only the first. The upper worker delegates on calls 1, 3 and 4 of each four-call cycle. This is not autonomous routing.
- The online loop takes 42 snapshots (84 RGB images), not 72 snapshots. Thirty skill requests reuse their corresponding upper packet (60 image uses). After the workers exit, the parent re-simulates each artificial stream and independently redraws every requested view. All 84 images, 42 packets and 843 slider states (time, position and velocity, including resets) matched. Bootstrap and post-run images are **not** policy reads. No cross-instance front-camera, wrist-camera or full-packet hashes coincided. This does not detect exchanges of genuinely identical contents or prove isolation against a malicious host.
- The portable reader checks the sealed commitments, reconstructs action blocks, holds, timing and grants, and rejects reordered or incomplete data. It cannot authenticate the machine or recreate sensor data from hashes alone. The common interval must span 13 seconds with at least 250 complete write/confirm intervals **per host**. All three lanes must finish, with at least two missed action deadlines during their assigned wait. See [registration](../2027-01-01-codex-435-rua-parallel-clock.md). This short test says nothing about multi-hour reliability, speedup or eligibility for the original physical benchmark.
