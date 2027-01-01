# 三个面板，共用一条 RUA 命令

[策略接入](../../../docs/vla_diag_rua_start.md) · [原生 439](../codex-439-rua-loaded-handback/README.md) · [442 后续窗口](../codex-442-rua-load-window/README.md) · [试验登记](../2027-01-01-codex-445-rua-lift-entry.md)

在仓库根目录运行，Python 3.10+、标准库，不使用策略、图像、GPU 或模拟器：

```sh
python -B -I -S scripts/vla_diag_rua.py list lift
python -B -I -S scripts/vla_diag_rua.py example lift --text
python -B -I -S experiments/shared/codex-445-rua-lift-entry/test445.py
```

`example lift` 只读 441 的误开对照。技能交还 60 次，其中 4 次转直控，4 次带载，4 次都能观察满十拍。高处失持 4/4，第一拍 0 次，第 2–10 拍 4 次；名义末窗 2/4，严格与宽松均 0/4。这些观测来自同一起点的四个指令，不是模型测评或新增物理执行。

- `freeze lift` 可多次指定 `--group` 或使用 `--all`。用原生 439 生成计划；旧 `--quartet` 对应统一入口的 `--group`。登记只读取适配器代码的摘要，不导入它。只有可信评测端可以使用 `run`。两入口调用同一宿主和永久账本，切换入口不重置键。
- `score` 按协议自动识别批次，不跨任务相加。`--text` 显示短表；默认标准输出 JSON 含 `outcomes`、`windows`、`transport`，`--out` 可另存原生报告，已有文件不覆盖。`report_sha256` 只针对原生 439 报告；`windows_sha256` 针对 442 完整诊断。`certified=false`，本地复算不能认证身份或仿真来源。
- `windows.all_events` 分母为高处双指带载转直控后连续观察满 10 拍的次数。`first_per_episode` 每局只计第一次机会；完整机会为零时失持率为 `null`。遇到重新委托或预算不足，显示截断，不算作成功保持。`tolerant` 只在 438 预定限制内允许近桌重抓和短暂低影响旁触，不能豁免高处失持。
- `wall_ns` 是策略控制段墙钟，含 `wait_ns` 与 `camera_ns`。相机缓存只复用同拍同视角；分列请求、实取和缓存命中。锁步等待不推进仿真，不是 Stage 7 部署速度。旧的覆盖工具和图表入口仍只接收 `pairs` 及 `contacts`，不会把提举误当成触碰次数。
