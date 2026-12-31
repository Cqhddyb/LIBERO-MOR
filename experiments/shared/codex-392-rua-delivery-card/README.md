# 交还后，指令是否到达了执行端？

**[查看五臂过程卡与误差曲线](report/report.html)** · [逐条件 CSV](report/requests.csv) · [完整 JSON](report/card.json) · [独立承诺](closed.json) · [登记](../2027-01-01-codex-392-rua-delivery-card.md) · [原始实验与限制](../codex-391-rua-post-return-actuation/README.md)

两处受扰后，原动作播放的严格成功都是 **1/4**，但原因不同。第一件受扰时的三条失败在第一件还未放手稳住时就已开始了第二件；第二件受扰时，三条失败都已经稳住了第一件，却未完成第二件的窗口。两组的反馈伺服都是 4/4，分别救回三条；另外各有一条原本就会成功。没有观察到做成第一件又失守的情况。

**适用范围：** 两个起点 × 两种指令 × 五种条件，全部有已知可行路径。实测 40 次交还、40 次拒绝旧权限、320 拍受控运动失配。第一、第二次交还当拍分别仍有 20/20、16/20 条触及相应物体。所有 20 条都取得独立回放，不另计为模型运行。相机只做计量，控制器读取实际末端位姿。不从这份校准推断模型的纠错能力。

```sh
python -B -I -S scripts/vla_diag_rua_delivery_card.py --example --verify experiments/shared/codex-392-rua-delivery-card/report
python -B -I -S scripts/vla_diag_rua_delivery_card.py --example --out my-return-report
```

可直接用浏览器打开 `my-return-report/report.html`。报告不加载外部资源；引用的 JSON、CSV 需在同一目录。规范卡摘要 `7ab181414ce7f5d0dc4bf56b94a361c6754c5c29787136879d9474058997a3ff`。

## 接入同一五臂协议的外部记录

在完整仓库用 Python 3.10+ 标准库运行，无需模型、GPU 或仿真器。不将第三方自报记录认证成官方物理或模型成绩。

```sh
python -B -I -S scripts/vla_diag_rua_delivery_card.py --ledger panel.json --seal <independent-sha256> --out my-card
```

`panel.json` 顶层仅含 `actor`（独立冻结的控制端、配置及测量栈 SHA-256）、`index`（0 或 31）、`first`（0 或 1）和 `records`。使用与仓库一致的排序、紧凑、ASCII JSON，每文件最后一个 LF 不参与规范 SHA。事先冻结 `jobs_for(actor,index,first)` 的五个键及顺序，由可信宿主落永久独占签发记录。不可按已看到的胜负重排、补发或以其他起点替代。终审方独立核原件后才给出 `--seal`。仅一条指令时，双向覆盖为 `null`。

- 记录形状对应 [391 物理读者](../codex-391-rua-post-return-actuation/read391.py)的 `recount` 和 `compare`。这是**同一原生轨迹和故障的接口复现**，不是任意轨迹或通用评分器。接入自己的自由策略请用[有序操作评测包](../codex-390-atlas-order-kit/README.md)记录动作后的 560 个观测点。这里的 native 必须与实际资格轨迹相同，两个播放条件保持提出的完整动作，两个反馈条件重新读取实际位姿。不能从哈希恢复物理动作或伪造另一份记录。
- `host` 从受信任的 [execute](../../../scripts/vla_diag_rua_post_return.py) 取得，保留授予、交还、旧权拒绝、相机等待和实付墙钟。`wire` 由 `transport` 从提出、实写和原始动作三条原件计算。`state_blocks` 按 `[0,140,160,420,440,560]` 切成五段，对各段有序的逐拍状态 SHA 列表再计算规范 SHA。独立无图回放必须得到与 `motion` 完全相同的凭据，不能将发出动作当作物理执行。
- `first_proposal_delta0` 与 `first_post_delta0` 是零基动作索引；事件 `first_ready`、`second_start`、`second_ready` 是已执行的拍数，从 1 开始。`camera_ns` 是 `wall_ns` 的子集。`wall_minus_sim_ns` 允许为负，不是模型等待。`absolute_gap_um` 保留每个受扰条件所涉目标的所有 560 个实测值；图上采首拍和每四拍，判分不降采样。
- `rescued` 只是反馈通过、播放失败的条件翻转；`restored` 另要求无故障可行，恢复分母是清洁通过且播放失败的对应请求。`fraction=null` 表示没有此类机会，不是恢复率为零。两个交还点的结果分别报告，不把相同起点上的多次条件当独立样本。
