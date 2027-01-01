# 433 · 取图、决策和实际写入同时进行时，宿主还有多少余量？

[实验记录](../2027-01-01-codex-433-rua-loaded-admission.md) · [计时接收器](../../../scripts/vla_diag_rua_timed_receiver.py) · [人工原件](loaded.json) · [返回接入文档](../../../docs/vla_diag_rua_start.md)

**用途：正式测策略之前先查宿主。** 此预检使用 MuJoCo 人工单轴滑块、两路真实相机渲染、两个隔离人工进程和 7 维连续控制字节。每拍真实走 25 个 2 ms 子步，另用独立计时器使物理回调总耗时至少 30 ms。这是人为阻塞，既不等于机械臂动力学成本，也不等于 GPU 压测。没有任务分、权重或训练数据。

```sh
# 从仓库根目录复核已有证据，Python 3.10+，只需标准库
python -B -I -S experiments/shared/codex-433-rua-loaded-admission/load433.py --verify experiments/shared/codex-433-rua-loaded-admission/loaded.json 97f0e4b2d68a24d4d2c4f8baac8bcbc73362099068dc244c78e6e6b3ac47b0c9
# Windows / Python 3.10.22 / MuJoCo 3.4.0 / GLFW / NumPy，本机自检，写新文件
python -B -I experiments/shared/codex-433-rua-loaded-admission/load433.py --new my-loaded.json
```

## 一次本机对照

| 等待方式 | 合格确认 | 写入迟到 p95 | 最大迟到 | 最小确认余量 | 保持 | 完整交还 |
|---|---:|---:|---:|---:|---:|---:|
| A 原先等待 | 280/280 | 10.415 ms | 16.027 ms | 3.409 ms | 20 | 3/3 |
| B 响应事件与高分辨率计时器 | 280/280 | 1.181 ms | 2.302 ms | 10.068 ms | 15 | 3/3 |

时间从第一份观测冻结前算起。每个接受点必须先收到合法回复；若未收到，评测端六轴置零、保持夹爪并扣除这一拍。两路都保持 20 Hz、280 次确认，A 实写 200 直控 + 60 技能，B 实写 205 直控 + 60 技能。A 有 13 次上层请求，B 有 14 次，B 末块只执行 5 拍。不能通过删除部分拍、改夹爪或让过期回复追溯生效提高分数。

**不要将 5 拍之差解释为固定性能增益。** 每路只测一次，顺序 A 后 B，渲染时间也不同。只说明候选路径能在这一人工负载下实际接通，不是给 [431 原先导](../codex-431-rua-online-feedback-parity/README.md)补判，更不是正式策略的实时评估。

## 若失败，看第一处越界

- `not_written`：在允许窗后才进入写入点，未再调用设备。
- `unknown`：发出后回调异常，是否执行未知，绝不能重发或假装没执行。
- `confirmed_late`：收到了确认，但已经过界；分开保留写入迟到、回调耗时和到确认总时长。

三种结果都终止本局；之前有效的拍只能描述已观察的时间段。接收器失败记录不提供任务成功率。标准库负控覆盖最后一拍、恰逢边界、再迟 1 ns、回调异常和关闭后拒绝重发。
