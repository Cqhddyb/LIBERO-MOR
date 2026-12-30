# Choosing a recovery tool after control returns / 自有仿真器接入

**One simulator session, one actual decision, two timed blocks.** This small kit has no private frames, reference answers, simulator, weights or model scores. Python 3.10+ standard library. After extracting it:

```sh
python -B -I -S example296.py
python -B -I -S test_live296.py
```

The first command launches a separate JSONL worker and connects it to a synthetic, synchronous simulator. The second tries all 64 combinations of initial assignment, user request, option rotation and reply, plus failures. The worker always answers A. This is a transport check, not an intelligent policy or a robot success.

### Connect your simulator

Replace `Fixture` in `example296.py`. This is for **a trusted simulator**, not hardware. Keep a single persistent private ledger path across restarts. Run a trusted worker in a separate environment without access to that path or the judge. Precommit the participant profile, episode ID, initial skill, user request and menu rotation before the rollout. Do not select the best rotation after scoring.

```python
from pathlib import Path
import vla_diag_rua_explicit_recovery as h

# Start the worker before the rollout. This example assumes you supply sim and grant.
with h.wire.worker(worker_argv, timeout=60) as ask:
    result = h.handback(Path('private-ledger'), grant, sim, ask)
print(result['arm'], result['outcome'], result['decision']['wait_ns'])
```

1. Run the first skill for 280 ticks at 20 Hz. At hand-back take `boundary_ns = h.clock()` **before** fetching/caching observations or constructing the grant. No simulation advances while waiting for the decision. The episode has a unique nonzero 64-hex `session`; use digests for `profile`, `state` and `chain`. `state` commits to the current physical state, `chain` to applied commands by `h.advance` starting from a fixed, disclosed seed. Bind the first 280 samples as `prefix = h.pin([h.base.segment(streams,280),events[0]])`. `sim.prefix()` recomputes this independently. `images` holds ordered SHA-256 digests from the trusted camera producer for this session and state. A cache must be validated against the producer, not itself.
2. `objects` is a list of two distinct lowercase display names. `goal` describes the user intent. `initial` describes the **attempted** first plan. `ap-br` means first to tray, second to basket; `ar-bp` reverses them. Submit `menu` 0, 1, 2 or 3. See `Fixture.grant()` for the exact dictionary. `sim.stamp()` returns a read-only snapshot with `tick`, integer `sim_us`, `state`, `session`, `chain` and `owner`. `sim.capture()` returns immutable front and wrist RGB bytes (256×256×3 each). The state and command chain must not change while reading these images or asking the policy.
3. The worker sees only `text` and base64 `rgb` (front then wrist). Its response is one line with `question` and A, B, C or D as `answer`; `example283.py` computes the question digest. Each choice specifies waiting or attempting the opposite first delivery **and** the second object's absolute destination. The function `route(initial, choice)` takes no user goal. It maps these commands to one of the four physical branches. No report, abstention or invalid reply silently becomes a retry.
4. `sim.execute(token, operation, confirm)` applies one 280-tick skill to the current geometry. The operations are `('wait', None)`, `('first', dest)` or `('second', dest)`, with `p` for tray and `r` for basket. For every tick, update the simulator and command chain and immediately call `confirm(requested, applied)` with **two independently recorded** byte strings: seven normalized little-endian float32 values, the last for the gripper. No rounding or re-encoding. Wait is exactly `h.IDLE`, not a frozen clock. Owner is the grant token until its last tick; on ticks 560 and 840 it must have returned to `supervisor`. A failed grant or timeout leaves an incomplete session. Inspect the ledger; never repeat it, including under another ID. Explicit invalid letters produce no grants or endpoint.
5. `sim.evidence()` is evaluator-only. Return `end` (the final stamp), `streams`, `events`, `motion` and `modes` **from measurements**, not a success flag. See the sample for the schema. For 840 post-step samples per string, `atoms` keys `ap, ar, bp, br` encode predicate bit 1 and direct support bit 2. `fingers` uses `first, second, tray, basket, bystander`, with one bit per finger. `collateral` records bystander contact ticks and maximum displacement (mm, degrees) over the whole episode. `events` are the segment-local first confirmed bilateral grasp, lift and transport ticks (one-based, missing `None`) for first, retry and second. A grasp needs three consecutive bilateral samples. `motion` contains three lists of 280 `[vertical_change_m, horizontal_distance_m]` samples relative to the **start of that segment** for first, first, second, including during waits. Use unrounded metres. The independent checker requires ≥30 mm height for lift and ≥100 mm horizontal distance on the **same** lifted sample for transport, both while the last three contact samples are bilateral. It recomputes these events before assigning credit. `modes` records prefix, idle or motion for each segment as in the example. `vla_diag_rua_split_card.py` derives strict, witnessed and low-impact outcomes from these observations. A hash check does not authenticate the simulator or independently establish the physical truth of a sensor reading.

### Read the clocks

`total_ns` measures host wall time from tick 280 through control return, **including** `pre_entry_ns`, camera retrieval, worker wait, ledger writes during the decision and grant execution. `decision_ready_ns` is cumulative from the same boundary. These overlap: never sum them. `camera_ns` times the read, not work that was done before entry. `judge_ns` is separate. Each completed suffix consumes 28 simulated seconds, regardless of host speed. This is a lockstep measurement, not a deployment deadline. Compare agent scores only after matching the observation boundary, command units, budget, exposure and judge.

**中文**：先用 `example296.py` 验通真实子进程，再把合成宿主换成自己的仿真器。上层只收双目与用户要求，明确选择“是否重试首件”和“次件送去哪里”，不是先让模型报告错误再由裁判猜动作。每拍核对施加动作、时钟、控制权；重抓和等待都占满同样的预算。模型超时或动作在途不明时，保留原票并停，不补发。自建宿主运行与封存轨迹查表必须分开报告。
