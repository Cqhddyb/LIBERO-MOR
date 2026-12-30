# When two convention errors cancel

[Registration](../2026-12-31-codex-336-rua-adapter-conventions.md) · [Independent hooks](probe336.py) · [OCP1 demonstration](wire336.py) · [Reply hashes](cancellation.json) · [Tests](test_probe336.py) · [Two-controller protocol](../../../docs/vla_diag_rua_open_control.md)

**只比较最终动作，会漏掉相互抵消的错误。** 把上层和技能工作端分开检查。先用已知图像和状态核读入，再用一组与观测无关的已知命令核写出。两端都交换 x、y 时，人工回声控制器的 6 份回复和正确实现逐字节相同，但独立读写检查均发现差异。这里测试的是接口约定，不是学习策略的能力。

## The counterexample

We pass three synthetic observations through the existing [host](../codex-333-rua-open-control/open_pipes333.py) and [worker](../codex-333-rua-open-control/open_worker333.py) codecs in memory for each role. A deliberately simple echo copies the position into three normalized command channels for ten ticks. **Never use this echo on a robot.** The request, correlation nonce and role bit are fixed within each comparison. We check the entire reply, not just its shape or action norm.

| Swap x and y on read | Swap dx and dy on write | Full replies equal to reference | Raw input exact | Command exact |
|---|---|---:|---|---|
| No | No | 6/6 (reference) | Yes | Yes |
| Yes | No | 0/6 | No | Yes |
| No | Yes | 0/6 | Yes | No |
| Yes | Yes | 6/6 | No | No |

The two single-error replies also match **each other**. From the final reply alone we cannot distinguish the two sides. The swapped model input does not change the original packet digest. Cancellation here follows from the echo's symmetry; a trained policy need not have it. In total these are 24 synthetic replies, **not 24 episodes**. There is no controller performance score, external inference, physics or latency measurement.

## Reproduce from the repository root

Python 3.10+ and NumPy, no model or GPU:

```sh
D=experiments/shared/codex-336-rua-adapter-conventions
python -B -I "$D/wire336.py" --verify "$D/cancellation.json"
python -B -I -m unittest discover -s "$D"
```

## Check your adapter before a run

From this directory, replace `unpack` and `export` with **trusted local** conversion hooks, not policy inference. Run separately for each upper and lower configuration. Do not give an untrusted worker the host code, evidence or other participant. No live requests or actions are required.

```python
from wire336 import observations
from probe336 import check, reading, writing

# Passing these two examples only checks the reference path.
unpack, export = reading, writing
card = check(observations(), read=unpack, write=export)
print(card['status'], card['inputs'], card['outputs'])
```

- `unpack(obs)` receives the real worker `Observation` type. Return the tuple `(instruction, front_rgb, wrist_rgb, state)` **before** model-specific resizing, normalization or pose conversion. The RGB arrays are HWC uint8, 256 × 256 × 3. State is a 9-vector of little-endian float32 world position, xyzw and two finger joints. Use the actual input path, not the probe reference. An antipodal quaternion represents the same rotation but need not be the same network input. `same_rotation` only checks closeness to either sign of this known reference within L2 distance 1e-6.
- `export(block)` receives a read-only, normalized float32 `(10, 7)` command challenge, independent of the input probe. Run the exact command path that should preserve it and return the resulting normalized block, **without executing it**. Inspect `first_bits` and `first_numeric` separately (zero-based ticks). Negative zero changes bytes without changing motion values. The last channel is continuous, not a sign bit.
- Absent hooks yield `null` for that direction; `incomplete` never passes. A malformed result, a raised exception or a changed value is a mismatch. The public diagnostic does not serialize exceptions, private arrays or model outputs. Only `match` means both tested boundaries preserved all fixture values.

**Scope.** These probes are for canonical raw boundaries. They do not check a model's hidden representation, whether it uses a sensor, or an arbitrary mapping from joint targets or absolute poses to OSC. If a skill has a different native action space, register independent native inputs and expected canonical outputs first. Do not manufacture a passing identity check by inverting the adapter under test, relabel a deliberate transformation as a model error, or give the same physical budget to a changed action horizon without rechecking it.
