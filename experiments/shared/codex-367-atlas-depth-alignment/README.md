# 只推点名物体，让两件物体前后齐平 / Which object should move?

[登记及中止记录](../2026-12-31-codex-367-atlas-depth-alignment.md) · [任务与裁判](../../../scripts/vla_diag_atlas_depth_alignment.py) · [完整名录](requests.csv) · [物理审计](complete.json) · [离线接入](portable.md)

同一初态，两条指令。请分别把黄油推到和布丁同一进深、或把布丁推到和黄油同一进深。既不告诉方向，也不给位移。两者最后齐平，只回答了“摆到了什么关系”，没有回答“究竟该移动谁”。角色是任务的一部分。对同一轨迹换指令重判可以测试裁判，但不是第二次模型执行。

**这是一项物理资格检查，不是模型结果。** 四个原工作面，各有四种候选物体两两组合、两个近远次序与两个左右次序。每张桌面还放一个白黄杯。共有 24 种工作面–物体图、96 个起点设计、192 个候选请求，只有 12 种有序物体语义和一个操作家族。物体图不是新房间，不能把这些请求直接加进[已测放置任务](../codex-262-atlas-placement-inventory/README.md)或据此声称独立任务已超过其他基准。

## Qualification results

| Surface | Designed | Matched initial pair | Pushes passing the assigned strict test | Both roles qualified | Released requests |
|---|---:|---:|---:|---:|---:|
| Main | 24 | 23 | 46/46 | 23 | 46 |
| Kitchen | 24 | 23 | 46/46 | 23 | 46 |
| Living | 24 | 24 | 45/48 | 21 | 42 |
| Study | 24 | 24 | 48/48 | 24 | 48 |
| Total | 96 | 94 | 185/188 | 91 | 182 |

**Three final alignments hid a path violation.** On starts 57, 59 and 65, moving the bowl reached the nominal target and ended aligned and released. Its peak vertical deviations were 5.522, 5.266 and 5.308 mm, above the 5 mm cap. Neither direction was released. We do not equate a height threshold crossing with a grasp. On 10 and 46, only the initial wrist image digest differed. No control was issued. Collection stopped on 10; the later supplement preserves both original observations, keeps the same rejection criteria, and allows subsequent unissued groups to proceed after initial RGB rejection. No image substitution or pixel tolerance.

All 188 active motions satisfied the symmetric relation, **including when rejudged for the opposite role**. No swapped reading passed the nominal site or strict rule. All 94 idle controls were negative. All 282 motions matched independent replays. This tests two different shortcuts: ignoring roles and ignoring the path. It does not estimate how often a learned policy takes either shortcut.

## How to read the evidence

The canonical pair uses the settled body origins, not the object boundaries, camera coordinates or nominal BDDL sites. Only the evaluator sees these values. The two texts must yield identical reset histories and both initial views. Different seeds are not a one-variable causal contrast. After 30 neutral ticks, each valid design has three **privileged** controls: one closed-side push per target and one shared idle. All execute 280 steps at 20 Hz. The 120-second control wall is a ceiling, **not** continuous deployment pacing. An early `done` never truncates a control. Every motion is played back in a separate non-rendering process and matched on commands, states, unrounded pose/contact commitments, simulation time and derived signals.

- `relation20`: the last 20 post-step samples all satisfy a depth separation of at most 20 mm. It is symmetric by construction. `nominal20` instead checks a role-specific BDDL site. These are different controls.
- `strict`: alignment plus the requested object at the other object's **initial** depth ±20 mm, lateral drift ≤20 mm, original surface support for all three and no robot touch throughout that final window. Require at least 1 mm of net signed progress during target contact. Over the whole trajectory, target height deviation ≤5 mm; reference and mug displacement ≤10 mm and no robot touch; all gravity tilts ≤10°. Bilateral contact is recorded, not interpreted as a lift.
- `low_impact`: the only change is at most two protected-object contact ticks in union; terminal clearance, tilt and displacement are unchanged. `first_strict20` records the one-based closing tick. An empty cell means there was no measurement or event, not a zero score.
- A pair is released only when **both** intended pushes pass, the swapped readings both fail and idle is negative. A failed control is not proof of physical impossibility. The eligible catalog is conditioned on this controller and renderer; it is not an unbiased difficulty sample.

## Recount and use

Python 3.10+ standard library from a full checkout. The verifier needs no assets, GPU, model, raw images or tapes. `tail367.py` is the complete reader: it verifies the pilot, the stopped prefix (including the two unmodified rejected captures) and the authorized tail. The original `audit367.py` is still usable for `pilot` only; the uninterrupted `rest` never existed. No public hash can prove what the original sensor measured without the host.

```powershell
$D = 'experiments/shared/codex-367-atlas-depth-alignment'
python -B -I -S "$D/tail367.py"
python -B -I -S "$D/audit367.py" pilot --index 1
python -B -I -S -m unittest discover -s $D
python -B -I -S "$D/bundle367.py" Alignment-367.zip
```

For example, at start 1 the butter push ended with a 6.627 mm depth gap. Both readings pass the symmetric relation at tick 200. Only butter was touched; that instruction first passes strictly at tick 222. Under the swapped instruction the pudding is still 101.538 mm from its requested depth. The old [213 slide](../codex-213-atlas-slide-handoff/README.md) is a different task and retains its original exclusions.

The verified ZIP contains 7 entries (88,510 bytes), SHA-256 `203cc55cc7e724fd5b16362da0328e1a321eca2a56dcfdedf956a01e9b738d8e`. Pass `11614bebc2a8650a2397bffd184a986d4b4866dbb5b33a654a3f6176c0e5e028` as the catalog pin for [the standalone CLI](portable.md). Do not give this evaluator archive to a policy.
