# 423 · 先用人工输入检查自己的连续控制策略

[接入指南](../../../docs/vla_diag_rua_start.md) · [实现](../../../scripts/vla_diag_rua_preflight.py) · [登记与结果](../2027-01-01-codex-423-rua-adapter-preflight.md)

在仓库根目录运行，Python 3.10+ 和 NumPy。`--demo` 只运行本目录的人工数值程序。`--upper` 和 `--skill` 会**实际执行**提供的本地 Python 代码；只能使用可信代码。不要把生产控制器连接到硬件或正式服务。程序没有防恶意提交的隔离保证。适配器有副作用、消耗模型预算或只允许一次执行时，不要直接拿来做试跑。

```sh
python -B -I scripts/vla_diag_rua_preflight.py --demo --require-hybrid --text
python -B -I scripts/vla_diag_rua_preflight.py --upper brain.py --skill motor.py --chunk 20 --require-hybrid --out check.json
python -B -I scripts/vla_diag_rua_preflight.py --upper direct.py --chunk 10 --text
python -B -I experiments/shared/codex-423-rua-adapter-preflight/test423.py
```

用同一工作端、通信、同拍缓存和写权限窗口，将物理环境替换为只接收动作的缓冲。每块的输入包含自检提示、变化的合成双 RGB 和三组本体字段；动作不影响下一帧。不读取任务、分配正式评测键、执行物理动作或打分。上层每块先获得一次输入，返回 `None` 才把同一拍交给技能。`float32[H,7]` 未归一化、非有限、类型错误、形状错误或再次委托都会被拒。H 在 1–20 中且整除 280。返回码为非零时先看工作端错误，不要派发正式执行。

- `skill_path=untested` 表示给了技能但本次未走到；`absent` 是只装了上层。默认可测纯直控或全委托。`--require-hybrid` 要求至少一次委托**紧接**上层实写；只有终拍交还或立即再委托均不够。真实策略可能在人工输入下从不切换，此时不能据此认定它不会切换。
- 数值哨兵：14 块中委托 4 次，4 次交还 = 2 次下一块直写 + 1 次再次委托 + 1 次耗尽。36 次读图请求 = 28 次采样 + 8 次同拍复用。280 个夹爪分量均不在 {-1, 0, 1}，全带按小端 float32 独立重建 SHA-256 为 `56a6bdf8e121fb5e8e1d8acb738d43982db51256b3f7f6c741f03ed5bb3e929a`。真实策略的夹爪常数或二值化不自动判错；字节一致并不保证坐标约定正确。
- `time_ns.loop` 分解为上层与技能阻塞往返、合成相机服务和其余开销。初始化至工作端就绪另列 `startup_ns`；停机与事后核验不在循环内。不是 GPU 部署延时，不测仿真或缓存加速比。`--out` 只新建，不存图、动作或本地路径。协议自检不能证明正式任务的能力、来源、策略身份或全部分支正确。
