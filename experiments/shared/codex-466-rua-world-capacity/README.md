# 先检查并存的四个环境，再发第一张票

[工具](../../../scripts/vla_diag_rua_capacity.py) · [实验登记](../2027-01-02-codex-466-rua-world-capacity.md) · [四权限协议](../codex-464-rua-matched-live-fanout/README.md) · [中止实例](../codex-465-rua-lift-timing-crossover/abort.json)

该检查只针对本地 Windows/GLFW 四世界、策略不在本机驻留、无图回放逐条启动的配置。单环境、不同渲染后端、同时加载大模型或并行回放都需另计。不要用作者机器的旧收据开启新实验。

```sh
# 从仓库根目录，只读复核本次收据，标准库 Python 3.10+
python -B -I -S scripts/vla_diag_rua_capacity.py verify experiments/shared/codex-466-rua-world-capacity/receipt.json c4b839f7b736285cea588b8a9354a72b4ce248a4897bde499ec0f59032c148fe
python -B -I -S experiments/shared/codex-466-rua-world-capacity/test466.py
# Windows 本机：替换为存在的绝对私库目录与附加停止标志。--out 必须是新文件。
python -B -I -S scripts/vla_diag_rua_capacity.py check D:/private-ledger --stop D:/project/STOP --out new-check.json
```

`check` 状态 2 表示拒绝；状态 0 只表示此刻未拒绝。异常、写盘失败或结果过期都不派发。`verify` 的 0 是复算一致，**包括正确地拒绝**。它不认证来源，也不复用过去的容量。无论哪一项都不会申请显卡、占用任务键或生成模型分数。

本次实测三个样本空闲 11.45、11.47、11.46 GiB，私盘约 178.61 GiB，无停止信号。单环境启动下限 11 GiB 会放行，四环境检查在派题前明确拒绝 `memory_bytes_low`。465 的历史启动值也过不了这一新下限，但当时是多个条件合并检查，不能倒推出它在第四次重置前究竟哪项失败。

## 接到受信宿主

在第一笔永久服务或任务占位**之前**创建 `Guard(private_root, append_receipt, extra_stops=(... ,))`。`append_receipt` 接受规范 JSON 字节并持久追加，异常即停止。一次四臂会话用一个 Guard，按下表调用；不要把手工 CLI 当作在线守卫的替代。失败后 Guard 关闭，既有占位不回滚，不能通过换进程或换卡绕过。每次资源检查之外仍须校验实际版本、独占、STOP、权限、起点和去重账本。

| 调用 | 严格大于的物理内存余量 | 检查位置 |
|---|---:|---|
| `check('start', 0)` | 14 GiB | 连续 3 个样本，间隔 3–6 s，最后一个不足 1 s |
| `check('open', k)` | 12.5、11.5、10.5、9.5 GiB | 初始化后，已有 k=0、1、2、3 个环境，**占下一臂之前** |
| `check('control', 4)` | 8.5 GiB | 第一次采图之前，检查 4 个已打开环境 |
| `check('replay', 0)` ×4 | 10 GiB | 关掉全部现场环境后，每个独立回放占位之前 |

全程私盘须 >20 GiB，根目录 STOP 及附加停止标志均应不存在。8 GiB 是既有硬下限；1.5 GiB 初始化、每个待开环境 1 GiB、额外 0.5 GiB 余量是**保守配置值，不是实测峰值**。回放另留 1.5 GiB 给新进程。这里不预分配内存，不承诺硬资源隔离。不同实例间有资源竞争时，仍须执行原来的运行时停止检查。
