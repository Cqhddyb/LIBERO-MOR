# Check the settled state, not only the task number

[实验记录](../2027-01-02-codex-504-core-handover-classes.md) · [Offline reader](../../../scripts/vla_diag_core_handovers.py) · [All 45 comparisons](report.json) · [Anonymous classes](classes.json)

**相同任务、种子和初态编号，并不保证控制开始时的物理状态逐位相同。** 十个原生策略各自内部的重复布局组 1,205/1,205 一致。跨策略 45 对中，24 对在共同适用的每一条记录上交接一致，另外 21 对没有一条一致。因而可以在通过交接检查的具体策略对上比较，但不能声称十个策略在逐位相同的物理交接上测试。这里的交接指环境静置结束、策略开始控制，**不是**技能向上层交回权限。

## Use on independent Core submissions

After [two or more full self-checks](../../../docs/vla_diag_quickstart.md), run from the repository root with Python 3.10+ and NumPy:

```sh
python -B -I scripts/vla_diag_core_handovers.py --out "$RUN_A" "$RUN_B" --text --require-match
```

- `--require-match` returns 2 after printing the report if any repeated layout within a run conflicts, or a pair fails to match at every mutually applicable position. Invalid submissions fail verification. Omit `--require-match` to inspect differences without gating. Omit `--text` to see the per-probe denominators, class vectors and conflicting positions. Rows use the frozen 560-position manifest order. Null is NC, not a failed or matching position. A probe with no joint support is unavailable. A positive comparison on the common subset does not certify equal sensor coverage.
- Check the raw controls and the launch configuration separately. This compares the recorded SHA-256 of the serialized simulation state following the settling phase. It does not authenticate participants, compare images, measure distance in state space, or equate physics engines. A different digest could reflect a tiny numerical difference. Do not declare scenes materially different, blame a model, or relax precision from these labels.
- For a new comparison, verify both arms against one frozen environment before paying for a long run. Record the simulator build, source state, reset sequence, observation and action contracts, step budget and handover digest. Keep a mismatch visible rather than silently substituting a different run. This CLI audits **completed Core** submissions; it is not a pre-run simulator or a certification of RUA control returns.

## Where the archived difference occurs

At each clean start the ten participants split into the same two groups. Within each group every pair matched on every mutually applicable position. Across groups no pair matched at any such position. This grouping describes the result; it was not used to choose which pairs to test.

| Group | Native policy IDs | Exact pairs within group |
|---|---|---:|
| A | `openvla_oft`, `pi05`, `cogact`, `pi0_fast`, `smolvla`, `tbdvla`, `molmoact2_libero` | 21/21 |
| B | `univla`, `groot_n1`, `intact_zero` | 3/3 |

| Registered comparison | Pairs that match at every shared position | Pairs with no match |
|---|---:|---:|
| Original eight, within | 13/28 | 15/28 |
| Two additions, within | 1/1 | 0/1 |
| Between the two batches | 10/16 | 6/16 |
| Separate external adapter 03 against the ten | 0/10 | 10/10 |

The external example is not an eleventh native policy. **The split already occurs inside the original eight.** All ten share 375 applicable positions after NC exclusions. Zero of these have one identical state digest across all ten. This finding neither invalidates each policy's own archived outcomes nor shows that any difference affected success. No frozen scores, denominators or task splits are changed.

## What remains comparable after a confirmed drop?

We re-used the [recovery clock](../codex-503-core-recovery-clock/README.md). Each policy pair must have the same starting state across its six executions (clean, displacement and slip for each policy). Both slip runs must have a confirmed drop and be observed through 60 ticks after the scheduled end of forced opening. `also_clean` is an additional count, **not** a further filter. Each pair uses its own support, not a new leaderboard.

| Left / right | Same start | Both dropped | Observed through H+60 | Also both clean | Regrasp by H+60 (L, R) | Regrasp by H+60 and finish (L, R) | Terminal strict: both / L only / R only / neither |
|---|---:|---:|---:|---:|---:|---:|---:|
| UniVLA / GR00T | 40 | 39 | 38 | 20 | 28, 27 | 16, 14 | 11 / 5 / 5 / 17 |
| TBD-VLA / MolmoAct2 | 40 | 40 | 40 | 34 | 31, 36 | 22, 30 | 20 / 3 / 11 / 6 |
| π0.5 / π0-FAST | 40 | 40 | 40 | 31 | 38, 33 | 33, 30 | 29 / 5 / 4 / 2 |

On 38 common trials UniVLA and GR00T each finished 16, but they both finished only 11. The other ten successes occurred on different starts. A timely regrasp does not guarantee a strict endpoint. A match at handover does not guarantee equal drop time, pose or difficulty. Across the 24 non-empty comparisons the eligible counts range from 28 to 40. The other 21 comparisons, the eight-way comparison and the original ten-way comparison remain **null**.

## Reproduce

```sh
D=experiments/shared/codex-504-core-handover-classes
python -B -I "$D/recount504.py"
python -B -I -S "$D/audit504.py"
python -B -I -m unittest discover -s "$D"
```

[Projection](equivalence504.py) takes only the original committed 67 shards and ten gates, verifies their file commitments and exports equivalence labels. The 030 external reference is included only for matching. The numeric labels restart separately at each of 155 slot-layout combinations; never compare label numbers across different layouts. Their first-occurrence order follows the participant order in the file, then the manifest. Recount verifies the existing 486 and 503 agreements. [Independent arithmetic](audit504.py) uses no scorer or third-party modules. Neither reader revisits private logs, resimulates a trajectory or explains an observed mismatch. Canonical report SHA-256: `97528b2a72b3a80177db82336e565871023b994a9baf178b870079a87ef57dbb`.
