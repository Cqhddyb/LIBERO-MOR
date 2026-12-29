# Placement judge preflight · 单目标放置裁判接入自检

This package tests an **evaluator**, never a policy. Python 3.10+ standard library only. No network, model, simulator or GPU. Keep it away from agent processes. These checks are public examples, not a hidden test of generalization. No raw trajectories or private model data are bundled.

先在空目录解压，用独立示例跑通，再将 `example_judge.py` 的 `verdict(row)` 换成你自己的物理裁判。不可把答案、评分器、任务表或物理特权信息传给被测模型。校验失败返回非零；成功不等于仿真本身已通过验真。原始物理与独立回放应在宿主侧另行核对。

```sh
python -B -I -S example_judge.py fixtures.json my-results.json
python -B -I -S check_endpoint.py fixtures.json --pin be9445c3aebeadc72caf4f0010a1e880768455ca623590f55d6c16d3743bd743 --check my-results.json
```

Replace `verdict(row)` in a copy of `example_judge.py` with your host's endpoint logic and repeat for **all five** inputs, using a new output filename each time. Do not replace the checker. Use these independently published canonical input digests, not hashes chosen by the submitter.

| Input | Cases | SHA-256 (canonical JSON) |
|---|---:|---|
| `fixtures.json` | 39 synthetic | `be9445c3aebeadc72caf4f0010a1e880768455ca623590f55d6c16d3743bd743` |
| `living-development.json` | 8 | `41f9e624f2d487ae2bb4768f18fdade847be6df70ad1093064a456b75285ab45` |
| `tray-development.json` | 16 | `bb8a6f43edff02907db64892235467ed49297343ce23c02ca756ca887f907561` |
| `living-transfer.json` | 32 | `9a5b2cdd146c007e8230133eacd69051b5718ed6f5276e0d1fc930510925d374` |
| `tray-transfer.json` | 64 | `649cd0b15e5420ebc9751e9c2ce882ed3467bab678053497edcf088cf2b42c6f` |

**Inputs:** `final` is the user's last effective goal (`ap`, `ar`, `bp` or `br`). `a/b` denote the two movable targets, `p/r` the two receivers and `x` a bystander. `initial` is the earlier user instruction. `selected` and `report` are untrusted and can be null. The last ten digits for each atom in `end.windows` encode native predicate + 2 × direct receiver support. `finger_ticks` counts monitored finger touches in this window per body. `others` excludes the requested target and destination; each entry reports robot contact ticks and maximum translation (mm) and rotation (degrees) over the entire episode. `other_union` counts those contact ticks once even on simultaneous hits. These aggregate inputs must be measured independently. They cannot prove that a simulator or sensor was truthful.

**Outputs:** preserve the ticket and order. `strict` requires the final native predicate on all ten ticks with no monitored finger contact. `tolerant` requires the same predicate and release of the requested target, at most two robot contact ticks in the union for other bodies, each maximum at most 10 mm and 10 degrees (existing numerical tolerance 1e-9). `supported` checks ten consecutive predicate-plus-support ticks only; it does **not** require release. The first two are separate criteria: neither implies the other. All three must be JSON booleans after a full motion, or all `null` when `ticks < horizon`. An incomplete motion must have `end: null`. Do not substitute the declaration for any missing result. This endpoint test cannot compute first-passage retention (`strict20`), timing, or overall deployment success.

**验收口径：** 当前请求为准，不能用最初指令、技能选择或 `DONE` 代替。严格判决看最后 10 拍谓词连续成立且所有受监测物体均无手指接触。低影响宽容判决看同一谓词、目标已释放、其它物体全程接触并集不超过 2 拍且各自最大平移与旋转不超过 10 mm / 10°。直接支撑另报。截断返回三项 `null`。真实记录与合成边界必须分开，绝不能把它们相加当作任务成功率的分母。

With `--check`, a conforming response returns exit 0. Field discrepancies return exit 2 with the ticket and affected fields. Invalid input, changed digest, repeated fields, malformed results, omission or reordering fail the check. To debug after checking, replace `--check my-results.json` by `--reference oracle.json` to write a separate reference file. Do not use it as an evaluator submission.
