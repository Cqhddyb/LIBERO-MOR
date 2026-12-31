# 同一条指令，换控制权后哪里变了？

[预登记](../2027-01-01-codex-405-rua-paired-path-card.md) · [采集两条路径](../codex-403-atlas-paired-hybrid-host/README.md) · [标准库复算工具](../../../scripts/vla_diag_rua_pair_paths.py) · [反例测试](test405.py)

这是**按需委托**的同任务对照。直控组只有上层，Hybrid 上层可以在每个块开始时选择自己控制，或者向独立技能请求该块。两组实际等待分别计入各自预算。若要固定两个端点始终同时提案，请用[双提案对照协议](../codex-370-rua-paired-diagnostic-card/README.md)。

## 用自己的策略做一次比较

1. 按 [403 指南](../codex-403-atlas-paired-hybrid-host/README.md)用同一个 `pairs.zip`、相同起点、相同块长度独立冻结并执行 Direct（不指定技能）和 Hybrid（指定技能）。固定且事先记录权重、接口、角色、技能可见信息、调用策略和批次顺序。两条路径各保管 `freeze` 给出的计划摘要和 `run` 的原始证据摘要。不能用 `receipts.json` 替代含实际交还和回放证据的 `evidence.json`。
2. 在仓库根目录用 Python 3.10+ 运行，四个大写摘要占位符替换成各自独立保管的值。`my-card` 应不存在。`--direct` 与 `--hybrid` 可按相同顺序各重复多次来交多个互斥批次，不能据成绩事后删掉某批。工具不知道用户没有提交的登记，外部审计者仍须对照预先承诺的总清单。

```sh
python -B -I -S scripts/vla_diag_rua_pair_paths.py pairs.zip --direct direct.json DPIN direct/evidence.json DSEAL --hybrid hybrid.json HPIN hybrid/evidence.json HSEAL --out my-card
```

3. 打开 `my-card/report.html`，逐条数据在 `requests.csv`，原始摘要和逐维计数在 `card.json`。将 `--out` 替换为 `--verify` 对照已生成的三份文件。无需重启模拟器、重新生成回答或发送任何动作。

## 怎么读

- **动作相同，不等于输入相同。** 首次不同的输入和连续动作按块定位，从 1 开始；相同块内先输入后写入。若第一块动作不同，下一块收到的图就可能不同。只比较普通观测包整体，不推测是哪个像素或关节引起分歧。
- **接触和结果。** 接触差异是机器人或指尖位图首次不同的物理拍。信号差异是任一逐拍记录不同；状态及原始物体和接触记录仅有整局摘要。交还时接触计数是授权最后一拍的机器人接触，不等于下一拍大脑一定接管，也不说明有伤害。单物失守指曾严格完成但末拍不再严格；双物顺序题看首件满足要求后又破坏保持条件，不混合分母。
- **成绩与归因。** 逐条严格得失只表示这两个配置的差异。即使成功数相等，也检查两边是否分别赢在不同的题。未观察差异不能证明全局等价，实际发生变化也不表示一定由动作传输引起。不能把模拟时间减墙钟当成负等待。无论结果如何，外部自报都不是独立执行认证。
