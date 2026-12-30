# A camera cache can lose every paired recovery without moving the total

[Registration](../2026-12-30-codex-299-rua-return-camera.md) · [Source hand-backs](../codex-289-rua-handback-frames/README.md) · [Original decisions](../codex-296-rua-explicit-recovery/README.md) · [All 32 transfer rows](table.md) · [Both splits](card.json) · [Host adapter](../../../scripts/vla_diag_rua_return_camera.py)

**An intentionally broken cache leaves 116/584 witnessed finishes at exactly 116/584. Yet all seven instructions that worked on both first placements stop doing so.** This is a controlled fault on the 8B worker's third menu (index 2), not an observed failure in the original runs. A camera read can be from the correct initial layout and the correct physical tick but from the wrong preceding skill.

## Same instruction, same physical recipient, different delivery of the image

At tick 280 there are two measured first-placement paths from each reset. Keep the actual path, instruction, two allowed views, option order, skill library, 840-tick horizon and judge fixed. Substitute **both** views from the other path in that reset, never a mix of sensors. Look up the exact same text and ordered image commitments in the already complete, stateless decision panel. A flip still acts relative to the **actual** initial dispatch. The physical path and judge do not move with the camera. This experiment makes no new model calls, does not simulate new trajectories, and measures neither rendering time nor live incidents.

| 8B, menu 2 | Wrong deliveries / 584 | Changed valid tools / both valid | Strict | Witness | Gains / losses | Recoverable errors fixed / 113 | Both placements / 292 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Verified | 0 | 0 / 544 | 137 | 116 | 0 / 0 | 22 | 7 |
| Use the first path for both | 292 | 83 / 524 | 96 | 87 | 11 / 40 | 23 | 0 |
| Use the second path for both | 292 | 83 / 528 | 141 | 116 | 11 / 11 | 23 | 0 |
| Exchange the two paths' images | 584 | 166 / 508 | 100 | 87 | 22 / 51 | 24 | 2 |

* The equal total hides **105 common finishes plus 11 gains and 11 losses**. The second-path cache changes the retry decision on 63/528 jointly valid references. Sixteen invalid replies replace valid ones and 20 previously invalid become valid. A rise from 22 to 23 individual rescues is not evidence of better feedback handling.
* The exchange preserves **every question and image in the batch**, the total retry count (102), invalid count (40) and second-object accuracy (246). The 2 paired successes after exchange are **not** among the original 7. Aggregate counts and input histograms cannot verify delivery. Conversely, the 2B worker's menu 0 yields the same 137 witnessed outcomes even with **all 584** inputs crossed. A stable score does not certify the camera path.
* Both single-source faults give the same observation to opposite initial placements. A deterministic, stateless supervisor cannot choose both wait and retry for that instruction. The collapse of the paired action test in this condition is a property of the intervention, not new evidence of inadequate model training. Never use these substitutions for a stateful participant.

[Full table](table.md): `first_wins` uses the `ap-br` image pair, `second_wins` the `ar-bp` pair. Tool and retry changes exclude invalid answers on either side. The card includes the matching denominator and changes in invalidity. A / B are correct first intervention and correct second destination, not choice letters. Strict is the final placement and release criterion. Witness adds exclusive support and actual target transport. `+ / -` compares witnessed finishes to **verified image delivery within this order**, not to always keeping the original assignment. Rescue also requires a stable error and a successful correction where keeping the original assignment failed. The last column requires correct commands **and** witnesses on both placements of the same instruction. The 584 references share 292 physical prefixes at 146 starts; the four orders are repeated measurements, not extra tasks.

## Run the checks

From the repository root, Python 3.10+ standard library:

```sh
D=experiments/shared/codex-299-rua-return-camera
python -B -I -S "$D/audit299.py" verify
python -B -I -S -m unittest discover -s "$D"
# For an independently sealed, complete 296 stateless worker log:
python -B -I -S "$D/audit299.py" grade dev PROFILE answers.json SEAL
```

The verifier first rebuilds the published scores, then checks each fault in two ways: via registered question IDs and via literal instruction, ordered RGB digests, option text, raw scores and physical evidence. Archive identifiers stand in for the live session and grant for this controlled join. They cannot retroactively prove which process owned a physical camera. Each fault is a separate offline analysis. **Never** enable a fault as a real cache fallback.

## Protect a new simulator

Use [ReturnCamera](../../../scripts/vla_diag_rua_return_camera.py) inside the trusted simulator's `capture()` callback. See the [executable example](test_camera299.py) in `test_drop_in_simulator`. Use a fresh session ID per reset. The host must hold the simulator at the boundary, own the clock, validate the role and obtain both digests from the authorized publisher independently of the cache. Each identity below except `role` and `tick` is a nonzero lowercase 64-character hex digest. Bind the camera calibration, role permissions, transforms and masking in `publication_profile`.

```python
from scripts.vla_diag_rua_return_camera import Boundary, Commitment, ReturnCamera

cache = ReturnCamera(capacity=8)  # create once in the trusted host

def capture_at_return(host, publisher):
    def live():
        return Boundary(host.session, host.returned_grant, host.tick, host.state_digest,
                        host.applied_chain, host.role, host.publication_profile)
    stamp = live()
    expected = Commitment(stamp, publisher.ordered_digests(stamp))
    # The source reports its own origin, not a copy of the requested stamp.
    views, hit = cache.read(expected, live, publisher.read_stamped_pair)
    return views
```

`read_stamped_pair()` must return `(source_boundary, (front_bytes, wrist_bytes))` after applying permissions, each immutable HWC RGB8 256×256. A mismatch fails closed. Do not ask the worker again or silently fetch another frame. `retire(session)` drops cached entries; it does not revoke permissions or replace the host's live session check. This reference implementation serializes a pair, including the producer callback; do not recursively use the same cache or wait on another reader from that callback. Start wall timing **before** preparing the camera commitment or preloading images. Do not infer a speed benefit from these counts.

**中文接入**：先核对上一段授权、物理状态与实际动作链，再看拍数；两路图像作为整体发布。独立来源的摘要不能从待测缓存自己生成。角色、权限或会话变化后不复用旧图。同分时也应逐条检查换图后新增和丢失的成功，以及同指令在两种交还下是否都通过。
