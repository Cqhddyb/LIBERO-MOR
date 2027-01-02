# Same zero, different failure: check the task and the judge first

[中文实验记录](../2027-01-02-codex-487-core-long-request-controls.md) · [Native evidence by task & slot](history.json) · [Related matched-request analysis](../codex-486-core-request-transfer/README.md)

**两道长程改令题都没有一个模型严格完成，但不应给出同一份失败诊断。** 换成白杯入微波炉并关门后，9 个语言消费者 × 5 初态里没有一次记录到手指碰白杯。交换两杯的左右盘分配后，45 次都碰过目标杯，43 次有至少一只目标杯形成三步双指接触。两题都没有一帧同时达成各自的两个子条件。旧要求仍分别严格通过 11 次、16 次。原场景有白杯、监视器也能测到它；这并不证明机器人从原位可以拿起它、能看清它，或训练见过它。

## Historical policy events

Each cell is **original / changed**, each side out of 45. The nine native language consumers share the same five starts per task. No inference about unseen tasks from these counts. INTACT-zero has no changed instruction and is not in these totals. A is `s0`; B is `C2_rebind`. Exact strings, target objects and destination predicates are checked against the two source tasks and the fixed Core manifest.

| 520-step task | Finger contact | Three-step bilateral contact | Both predicates at once | Ten strict steps | Strict at end | Relaxed at end |
|---|---:|---:|---:|---:|---:|---:|
| Change the mug, keep the microwave and closing requirement | 44 / 0 | 44 / 0 | 37 / 0 | 32 / 0 | 27 / 0 | 35 / 0 |
| Exchange two mug-to-plate assignments | 45 / 45 | 43 / 43 | 34 / 0 | 31 / 0 | 23 / 0 | 23 / 0 |

The two-mug events refer to **either** target, not both grasps or a particular order. A single full-goal event requires both predicates in the same frame. No B row reached that event, so a longer hold rule alone cannot explain the zero. First success, follow-up and terminal success are different events. See [the exact five-bit vectors](history.json) for each policy, with `null` for unavailable fields. The original feasibility and calibration checks supplied no successful B witness in their public samples: replay parity does not mean success.

## What the controls establish

- **Endpoint controls** ([pilot](pilot.json), [remaining](remaining.json)). At each of ten local handovers, test an untouched scene, a manually constructed A, a manually constructed B, and each partial B. Only these evaluator fixtures reposition mugs or set the door. Hold the gripper open for 40 steps at 20 Hz. Compare four predicate bits with the raw positions, hinge or contact geometry. All 50 terminal windows match the intended truth table, and each of the 20 complete states satisfies the corresponding ten-step strict test and twenty further steps. The 30 untouched or partial states pass neither. `env.check_success()` is the **original** task: it misses all ten complete B states. A policy must never receive these privileged labels.
- **Failed initial sensor fixture.** A separate static overlap activated the monitor, but the specifically chosen first collision-geometry pair had no raw contact in 20/20 cases. That check was inconclusive. The original receipts retain both fields. No retries or retained successes from it.
- **Independent pad controls** ([receipts](pads.json)). Align the nearest mug-box vertex to each pad from outside, then test a 0.5 mm overlap and a 50 mm gap. Do not step physics. Count all collisions by mug body and finger geometry, independently of the ownership map. All 40 positive states had the intended pad contact and the correct monitor bit, with no false indication in the 40 gap states. Neither the other finger nor the other mug was flagged. This rules out blanket exclusion of the white mug in this local build. It cannot verify every historical frame.

**Not established:** a successful policy rollout from the original start, training exposure, or whether language, geometry and motor control can be separated here. A constructed endpoint is not a solution trajectory. Nothing here changes Core scores.

## Recompute without simulation

From the source checkout with Python 3.10+ (the last line uses NumPy for a synthetic geometry test):

```sh
D=experiments/shared/codex-487-core-long-request-controls
python -B -I -S "$D/long487.py"
python -B -I -S "$D/audit_controls487.py" pilot
python -B -I -S "$D/audit_controls487.py" remaining
python -B -I -S "$D/pads487.py"
python -B -I -m unittest discover -s "$D"
```

The public receipts contain event bits, digests and counts, not full simulator traces. Recomputing verifies those receipts and the arithmetic, not a new replay.
