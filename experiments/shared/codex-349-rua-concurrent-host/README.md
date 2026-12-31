# Three concurrent Open Control hosts: what a matching packet can and cannot prove

[Study log](../2026-12-31-codex-349-rua-concurrent-host.md) · [Design](plan.json) · [Public receipts](host.json.gz) · [Card](card.json) · [General reader](../../../scripts/vla_diag_rua_parallel_check.py)

**三实例同时运行时，同起点的输入、控制和物理状态均与串行对照相符。但不能只靠本体数值排查串线。** 三个环境执行同一运动时，跨实例同拍的 84 对本体输入全部相同，前视和腕视各 84 对均不同。这是检测盲区，不是已发生串帧。请在[本体采集处记录实例、时刻和来源](origin.md)，而不是到发包时再补标签。

## Observations

Each of three independent MuJoCo hosts ran once alone and once concurrently with the others. The measured common control interval lasted **3.681 s**. It contained **26, 27 and 27** complete blocks from the three concurrent runs. Each run has 28 blocks of ten actions at 20 Hz. This is a short functional check with two deterministic worker processes per host, **not** a load test over hours, a speed comparison, a manipulation trial or an evaluation of a trained model.

| Compare serial with parallel at the same start | Matched / expected |
|---|---:|
| Reset and post-step state commitments | 843 / 843 |
| Observation packets (text, front, wrist, proprioception) | 84 / 84 |
| Proposals, both workers, including the unused proposal | 168 / 168 |
| Applied action steps | 840 / 840 |
| Scheduled skill returns | 63 / 63 |

Across all six runs, 168 fresh camera pairs produced 336 acknowledged replies. **126/126** skill grants ended at the registered boundary; 120 left time for another action. Each of the 42 scheduled early takeovers switched to a different command. These are scripted transitions, not decisions to intervene learned from feedback.

**Can a cross-instance substitution be detected?** At each decision compare the three unordered pairs of *different* hosts. Both modes gave the same counts. Of 84 same-index pairs, the full packets, front views and wrist views were each identical in **0/84**. Instructions matched **28/84**, as expected for two layouts using the same text. The nine float32 proprioceptive inputs matched **84/84** despite different scenes. Whole physical state and the proprioceptive input are different quantities. Swapping identical bytes is invisible to a content check. No substitutions were applied to the real controllers.

| Sum of three per-host budgets (s) | Sim | Control wall | Packet | ↳ Camera within packet | Both worker waits | Dispatch | Other |
|---|---:|---:|---:|---:|---:|---:|---:|
| Serial | 42 | 11.013 | 2.773 | 2.752 | 0.967 | 7.263 | 0.011 |
| Concurrent | 42 | 11.061 | 2.772 | 2.751 | 1.189 | 7.089 | 0.011 |

Sums of per-host time are **not** elapsed batch time. Values rounded independently. Each control wall budget includes packet preparation, waits, dispatch and residual time. Camera work is inside packet preparation; do not add it again. Waiting for both workers increased by 0.222 s in aggregate while total control time changed by 0.048 s. The ordering was fixed; there is no estimate of a causal concurrency effect. Reset, two warm-up reads, readiness barrier and process launch/exit are separate. Work still pending in a worker at the first query is charged to that wait.

## Verify from a checkout

Only the first command needs the Python standard library; the others also need NumPy. No simulator or model is required. **Do not rerun collection.**

```sh
D=experiments/shared/codex-349-rua-concurrent-host
P=384f486632544f4396b981a53b42741d06ef4242baf3cc605718b94c2518bca3
S=61fc57606b80183c125fd4f09c6ce95c5de108f5cee58492968492276dca7852
python -B -I -S "$D/audit349.py" --pin "$P" --seal "$S"
python -B -I "$D/read349.py" --seal "$S"
python -B -I scripts/vla_diag_rua_parallel_check.py "$D/plan.json" "$D/host.json.gz" \
  --pin "$P" --seal "$S" --check "$D/card.json"
python -B -I "$D/test349.py"
```
## What constitutes a concurrent run?

The [design](plan.json) fixes three living-room handovers from the [camera controls](../codex-333-rua-open-control/readbacks.md), two with the same instruction and different layouts, the third with a different target. Six new host sessions, two fresh processes per session. First run the three in isolation. Warm three new independent simulations, synchronize readiness, then run them together. The same single-read protocol applies in both conditions. At each decision the host captures one fresh front/wrist pair, freezes the input, and gives identical data to both controllers. The agent and skill are queried in **sequence** within each host; it is the three hosts that run concurrently.

The evaluator records a shared monotonic time origin. For each host, the interval from its first control capture to the completion of step 280 sits inside the control budget. Take the intersection of the three intervals. Each host must complete at least one **whole** ten-tick segment, including acquisition, both responses and all ten physical steps, inside this intersection. Concurrently running three Python processes is insufficient. Conversely this test does not require instructions to execute simultaneously on different CPU cores.

The [two sentinels](probe349.py) exercise the early-takeover protocol. They are not learned policies. The predetermined writer sequence is skill, direct, skill, skill, repeated seven times. The selected continuous motion makes a small horizontal out-and-back movement with an open gripper. It intentionally ignores the images: changed input must not change the subsequent physical path. The other reply encodes all 32 digest bytes from its actual observation in 32 float coordinates; these are verified **and never dispatched**. Both processes also return the original packet acknowledgements. The [independent reader](audit349.py) rebuilds both proposals separately and checks all six command histories. Neither reader reconstructs RGB or the underlying dynamics from hashes.

## Apply to another trusted host

1. First validate [single-read delivery](../codex-333-rua-open-control/one_read333.md) and the process shutdown contract. Choose a non-scoring schedule with at least two distinct reset anchors, no hidden draws and a common monotonic time base. Use the same code, actor IDs, arm and physical handovers in both conditions. Register the design, including the selected arm, actor and code digests, and for each lane its ordinal, reset anchor, initial state digest and literal instruction. The condition changes the run identity, **not** the observations or reset. Store the plan hash before execution. Do not reuse this study's registrations.
2. The [generic verifier](../../../scripts/vla_diag_rua_parallel_check.py) provides `jobs(plan)` in the required serial-then-parallel order. Reserve the entire schedule before launch. For each job, draw a new random 32-byte nonce represented in hex, set the private host episode to `pin([job['key'],nonce])` and save `key`, `nonce`, `wire`, `record`, `spans`. `wire` and `record` come from `one_read333.execute_pipes`. Each `[begin,end]` in `spans` measures the actual fresh capture through the last step of its ten-tick block in integer nanoseconds relative to the **same** monotonic origin for every job. Do not re-zero each host. Do not provide the stamps or the condition to either controller.
3. Seal `{'plan':plan_pin,'runs':runs}` independently. `matched` requires both overlap and agreement. The comparison checks observations and both proposals up to the last common action history; equal bytes in different lanes are a detection limit, not evidence of stale inputs. Treat any missing or unverified run as incomplete. Never score this interface probe as manipulation performance. For new probes also verify **correctness** of the expected commands with an independent reader; two identical broken responses can agree.
