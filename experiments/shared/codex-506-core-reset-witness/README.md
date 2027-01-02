# Did the pose agent and the native policies get the same physical start?

[登记与边界](../2027-01-02-codex-506-core-reset-witness.md) · [RUA 双轨原始汇总](../codex-024-rua/README.md) · [逐策略、逐任务结果](report.json) · [全部原生两两对照](../codex-504-core-handover-classes/README.md)

**同一题不一定是同一起点。** 024 工具代理的锁步和实时交接 39/39 一致。把这两轨共同的起点逐题与原生 **Core** 对齐后，七个原生策略逐题相同，另外三个没有一题相同。这里比较的是策略拿到第一次控制权时的物理状态摘要，不是控制过程中的技能归还。它既不能说明差异的物理大小，也不能证明任何分差由此产生。

| Native Core participants | Own Gate vs first Core start | Exact vs tool conditions, **per policy** | Distinct matching starts, per policy |
|---|---:|---:|---:|
| OpenVLA-OFT, π0.5, CogACT, π0-fast, SmolVLA, TBD-VLA, MolmoAct2 | 7/7 | 39/39 | 24/24 |
| UniVLA, GR00T, INTACT-zero | 3/3 | 0/39 | 0/24 |

The 39 conditions are 24 clean and 15 later displacements on the same 24 starts (8 tasks × 3 initial slots). State equality is checked **before** displacement or any model commands. The comparison uses the actual [tool-agent pair ledger](../codex-024-rua/pairs.json), not the skill demonstration or a new rollout. The native references here are **Core**, not a new verification of native Pace logs. Identical starts would still not give a bounded pose tool the same permissions as an action policy.

## Why a green Gate is insufficient

The Gate's repeated model call tests action determinism. We separately checked its simulator digest against that participant's first clean row: **10/10** agree. This makes that single row useful as an early warning, not a certificate for all starts. A matching task ID, seed, or published evaluator version alone did not ensure cross-runtime identity.

- The independent [external 03 run](../codex-030-benchmark-execution/external_core.json) matches the earlier feasibility check on **20/20** clean and **11/11** changed layouts at initial slot 0, but not the tool agent on **any of 24** overlapping starts. External 03 is not an eleventh native model.
- None of the ten native submissions matches those feasibility starts (per policy: 0/20 and 0/11), or the ten [CPU fixture resets](../codex-487-core-long-request-controls/) before their manual changes (0/10 each). These controls are not evidence of impossible tasks or wrong model scores. Public comparisons with no common condition use `exact: null`.
- The code check covers seven Git snapshots, **not** deployed binaries, solver state, model assets or camera images. Matching the digest of the flattened simulator state does not guarantee an identical future. No bytes-to-distance inference, no tolerance, no new denominator, no change to existing cards.

## Recount

```sh
D=experiments/shared/codex-506-core-reset-witness
python -B -I -S "$D/audit506.py"       # standard library only
python -B -I "$D/recount506.py"       # NumPy; add --json for all intersections
python -B -I -S "$D/source506.py"     # optional; needs the Git history
python -B -I -m unittest discover -s "$D" -p 'test*.py'
```

[The released evidence](matches.json) has ten rows in `order`. Each begins with the participant's own Gate comparison. The next 20, 11, 39 and 10 bits refer to the feasibility clean and C1 starts, paired tool conditions and CPU controls, in frozen manifest order within each block. [The archive-side check](project506.py) verifies file commitments before decoding. A public recount verifies the frozen projection and reconstructs its denominators. It cannot reauthenticate private inputs, resimulate a physical trace or diagnose a numerical cause by itself.
