# 只交换指令，画面和工具完全不变

[设计与预登记](../2027-01-01-codex-382-rua-same-view-intent.md) · [题目承诺](plan.json) · [评分模块](../../../scripts/vla_diag_rua_same_view.py) · [控制结果](controls.json) · [原图来源](../codex-378-rua-midreach-relocation/README.md)

一张图里手正伸向黄油，另一张图里黄油向外移动了 9 cm。第一次问“推黄油，和黑碗齐平”，第二次改问“推黑碗，和黄油齐平”。**前后两帧和菜单完全一样，前一问要更新位置，后一问不能更新。** 如果画面里没有移动物体，两问都必须保持。手可能在处理别的请求，所以这里只问要不要更新指定物体的横向位置，不让它继续执行一条不匹配的旧路径。

每个复位包含两种接近方向、三种环境和两条指令。固定提示、独立无记忆答复。普通组只看图与指令；对照组额外获得一行跟踪器事实，说明移动物体的名字或没有移动。跟踪器不说谁是目标、应当怎样选。后者具有额外信息，**不参加普通视觉排行**。

## 为什么不能只给逐问准确率

| 对照 | 单问对 /96 | 有移动双问均对 /32 | 静止双问均对 /16 | 手与指令同向 /48 | 异向 /48 |
|---|---:|---:|---:|---:|---:|
| 固定保持 | 64 | 0 | 16 | 32 | 32 |
| 只看后图，库 A | 64 | 0 | 16 | 48 | 16 |
| 只看后图，库 B | 64 | 0 | 16 | 48 | 16 |
| 文字传感器与指令匹配（特权） | 96 | 32 | 16 | 48 | 48 |

前两种视觉程序复用 [381](../codex-381-rua-visual-exposure/) 已封的选择，之前在手与指令同向时均能选对 48/48。新表中，32 对移动双问各有两个相反答案。确定性、无记忆且忽略指令的程序在每对中至多答对一问；另 16 个静止对最多答对 32 问。因此不读指令的上限是 64/96，移动双问全对上限为零。这不是随机或带记忆系统的逐次上限。两种视觉程序都恰好一半全保持、一半全改道；只给它们一个 64/96 会掩盖与固定保持的差别。

## 重建与计分（Python 3.10+，仓库根目录）

```sh
D=experiments/shared/codex-382-rua-same-view-intent
python -B -I -S -m unittest discover -s "$D"
python -B -I -S "$D/read382.py"
python -B -I -S "$D/read382.py" --controls
```

主办端把每个独立工作端的 JSON 严格解析为 `keep`、`redirect` 或 `None`（格式不合格），仅在核验全体已登记回执和输入后，把 `(权限, 复位, 手的接近方向, 事件, 用户角色)` 到解析值的完整映射输入 `score`。工作端不得收到这些键。缺失回执不得计作 `None`。主指标是移动双问均对，辅报静止对、同指令三环境、两条指令六问、整复位十二问、误改道以及两权限间成败变化。这些是决策诊断，不是新任务或执行成功率。公开复算不涉及真实图、模拟器和模型。

## 第三方真实接入

[主办端回调](../../../scripts/vla_diag_rua_intent_host.py) · [报告命令](../../../scripts/vla_diag_rua_intent_report.py) · [不使用真实图的完整演练](test_external382.py)

1. 在隔离端固定模型、预处理、贪心解码（至多 24 个新词元）、资源、环境和传输方式。由主办者独立保存配置摘要、权限与消费登记，不要仅信参与者自报。注册摘要不是运行授权。不得给同一被试换名重试。
2. 用 [380 的工作端协议](../codex-380-rua-midreach-card/README.md)接收 `packet` 并返回带词元、原始文本和计时的字典。这里每次都只需回答一个工具，且必须无状态，不能按提问顺序记忆答案。传输必须在外部隔离并限制超时；不要在主办进程加载第三方模型或执行输出。
3. 主办端在全新私有目录按下例发题。`admit(policy, key)` 只有在已获准且全局独占消费新键后才返回 `True`。`load(source)` 从主办端**已授权**的本地帧库返回第 12、16 拍两份 `bytes`，均为 256×256×3、行优先 RGB8。每对只取一次，同对四问共享这份不可变输入。`exchange(packet, seconds)` 只把字节包交给隔离端。三个回调和大写变量均为主办者提供的受信输入；Git 包不含原图、密钥或调度器。

```python
from pathlib import Path
import sys
sys.path.insert(0, str(Path('scripts').resolve()))
import vla_diag_rua_intent_host as host

plan = host.register(POLICY_SHA256)
assert host.pin(plan) == PREVIOUSLY_PUBLISHED_PLAN_SHA256
seal = host.run(plan, PREVIOUSLY_PUBLISHED_PLAN_SHA256, PRIVATE_REGISTRY, admit, load, exchange)
```

也可先用 `python -B -I -S scripts/vla_diag_rua_intent_report.py --register "$POLICY_SHA256"` 查看登记内容和摘要。私有目录及其 `intent-<计划摘要>` 子目录均支持 `STOP`。超时、停机、错图或中断不自动恢复。原始文件留在主办端，保存独立的计划摘要和结束摘要。

```sh
python -B -I -S scripts/vla_diag_rua_intent_report.py --ledger "$LEDGER" --plan "$PLAN" --seal "$SEAL" --out new-report
```

`LEDGER` 指上述子目录的 `ledger.json`。将 `--out new-report` 换为 `--verify new-report` 可逐字节核验 HTML、卡片 JSON 和逐问 CSV。公开记录证明计数与已封回执一致，不能单凭摘要证明硬件、摄像头或不可信宿主的真实性。
