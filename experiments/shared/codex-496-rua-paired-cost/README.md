# Does less wall time mean a faster policy?

**16 对之中有 9 对，Hybrid 让宿主等策略等得更久，整段控制却更早结束。** 两端实收输入、指令动作、物理状态与判分都一致。不能把墙钟差直接叫作推理差。这个例子不是新模型排名，也没有关闭缓存再做对照。

[Protocol / 中文记录](../2027-01-02-codex-496-rua-paired-cost.md) · [Measured delivery evidence](../codex-478-rua-crossed-carry/README.md) · [Clock card](card.json) · [Paired reader](../../../scripts/vla_diag_rua_paired_cost.py) · [Independent recount](audit496.py)

## Run the comparison

From the repository root with Python 3.10+ standard library. These commands only verify and read receipts.

```sh
python -B -I -S scripts/vla_diag_rua.py compare --cost --example --text --expect dc43b574e4fc6e9105ea80a51563f8ac9eae46cebb8938697c2fd43de23c4b88
python -B -I -S experiments/shared/codex-496-rua-paired-cost/audit496.py
python -B -I -S -m unittest discover -s experiments/shared/codex-496-rua-paired-cost
```

For your own [two independent native `lift` or `carry` receipts](../codex-479-rua-matched-delivery/README.md), use the same panel, requests and action block size. Supply independently saved plan and evidence digests. `--out` must be new. This is a lockstep comparison, not an elapsed-time correction or deployment qualification.

```sh
python -B -I -S scripts/vla_diag_rua.py compare --cost \
  --left left.json LEFT_PIN left.json.gz LEFT_SEAL \
  --right right.json RIGHT_PIN right.json.gz RIGHT_SEAL --text --out clocks.json
```

- `submission.rows` gives the raw episode clocks and signed **right minus left** differences. Use `all_pairs` for full accounting; `same_path` additionally requires identical packets, commands, contacts, states and event traces. It is `null` if no pair matches, not zero cost. Inspect `same_config` separately; equal digests cannot authenticate a controller. Unequal actions can change the computational workload as well as the task outcome.
- `wait_ns = upper_ns + skill_ns`. The upper worker also spends time choosing whether to delegate. Both measurements include transport, synchronization and worker overhead, not just model compute. `wall_ns = wait_ns + camera_ns + other_ns`. Camera cost is already inside wall. The residual includes physics, packet work, logging and scheduling; its internal split is unknown. `wall_minus_sim_ns` can be negative. `replay_ns` is evaluator work, not inside the control clock. Wall covers control, **not** setup and shutdown.
- `calls.all` is one sampled sum per block. `after_return` uses only the next call chain after an actual skill grant, even when the next call delegates again. A grant at the horizon has no next query. `to_direct` and `redelegate` partition that set. Latencies use nearest-rank quantiles and are `null` in empty groups. `over_50ms` counts call sums strictly longer than a single 20 Hz tick. It is **not** a deadline miss count: the action blocks last multiple ticks, per-block camera timings are missing, and simulated time was paused. Do not infer a real-time success rate.

## What the original receipts say

The same fitted controller at four starts, four requests per start, 280 simulated ticks per execution. All 16 pairs have equal recorded inputs, delivered commands and physical outcomes. All strict scores are zero: timing parity is not manipulation success. These are sums over the same 16 requests on each side, not elapsed batch time.

| Seconds or count | Direct | Hybrid | Hybrid − Direct |
|---|---:|---:|---:|
| Simulated time | 224 | 224 | 0 |
| Control wall | 104.4581 | 103.4178 | −1.0403 |
| Camera | 21.6303 | 22.1457 | +0.5155 |
| Upper worker | 0.8713 | 0.8650 | −0.0062 |
| Skill worker | 0 | 0.3971 | +0.3971 |
| Other control work | 81.9566 | 80.0099 | −1.9466 |
| RGB requests / captures / cache hits | 896 / 896 / 0 | 1,344 / 896 / 448 | +448 / 0 / +448 |

The 448 additional requests did not require additional RGB captures. They do not tell us how much time an uncached implementation would have taken. During the eight pairs that ran Direct first, the Hybrid wall difference was **+0.993 s**; during the eight that ran Hybrid first it was **−2.033 s**. These groups used different starts. Neither order nor caching was isolated as a cause. The total worker wait difference was positive in both groups (+0.211 s and +0.180 s). Averaging away the sign reversal would hide the problem.

Of 224 actionable returns, **208** delegated again and only **16** switched to Direct. The P95 of post-return calls was 4.343 ms overall, 4.349 ms on repeat delegation and 2.511 ms on switching to Direct. No chain alone exceeded 50 ms. There were no loaded switches here. The [separate lift control](../codex-441-rua-grip-fallback/README.md) changes a gripper command in all four pairs. Its all-pair costs are available, but it has **no** equal-path timing comparison. Do not add those four pairs to the 16.
