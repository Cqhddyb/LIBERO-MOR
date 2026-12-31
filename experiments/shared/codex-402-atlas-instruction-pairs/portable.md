# 同一个起点，两条相反指令 / Atlas instruction pairs

**评测者读，不能交给策略。** 评测包提供独立的 BDDL 生成器和过程裁判；它没有模型、模拟器或素材。控制端只能收到自己的原始指令、协议允许的普通观测和预算。不得传入文件名、编号、另一个指令、物体位置、分割、物理量、初始间距、裁判结果或未来动作。请隔离策略与可信宿主。同一条轨迹换判不增加分母。

## 一分钟检查（解压目录，Python 3.10+ 标准库）

向发布者独立核对 ZIP 和 `catalog.json` 的文件 SHA-256。下面将 `CATALOG` 替换为后者，将 `ACTOR` 替换为受测策略、权重、预处理和控制配置的独立 SHA-256（64 位小写十六进制）。不要只信来路不明的文件自述。

```sh
python -B -I -S pairs.py --pin CATALOG list
python -B -I -S pairs.py --pin CATALOG example
python -B -I -S pairs.py --pin CATALOG --pair 400-00 export one-reset
python -B -I -S pairs.py --pin CATALOG --pair 400-00 register ACTOR
```

`example` 重读四份来源各一对合格物理控制，`policy_score=null`，不能当成绩。`export` 创建全新目录，每个起点有 `binding.json` 和两套 `0/1.bddl`、`0/1.txt`。多对用多个 `--pair`；省略时为**整个清单**。从登记、执行到评分始终使用同一范围。任何子集都必须标注，不能只交表现较好的一侧。登记输出 `registration` 和 `commitment`；将它们置于独立保管并按 `jobs` 顺序先核销再执行，每个新键只执行一次。历史许可无效。已占、失败、超时或未知不补发，未完成不出完整分数。

| 来源 | 改变的指令部分 | 物理顺序及判据 | 时限 |
|---|---|---|---|
| 367、373 | 移动对象 | 移动第 0 或 1 件去对齐另一件，第 2 件为旁物。仅看最后是否齐平无法判明动了谁。 | 280 拍 / 120 秒 |
| 400 | 参照对象 | 第 2 件始终是移动物。指向第 0 或 1 件时移动方向相反，两件参照都须保护。 | 280 拍 / 120 秒 |
| 389 | 先后顺序 | 第 0 和 1 件都要对齐第 2 件，先移动指令点名的第一件。第二件不能提前接触或提前移动。 | 560 拍 / 240 秒 |

## 自己的策略

1. 从各自的 BDDL 以登记种子独立复位，单臂 OSC 七维归一连续控制，20 Hz。固定 30 拍中性预稳后核 `screen`：初始 30 拍历史和末态、两张 256×256 RGB、前视分割与逐物面积、初始支撑和稳定性、相对位置。`gap_um = x₁−x₀`；`gaps_um[j] = x₂−xⱼ`，参照与顺序任务同样存放，但裁判解释有区别。初始签名来自绑定栈；同种子不足以保证复位一致。可信宿主需实现相同复位、取像和逐拍测量（原仓库 `run213.Monitor`、`run367.pictures`）。无法匹配时另登记，不得复制 `screen` 充当实测或填零。不得从 BDDL 返回的成功提前停止。
2. 每拍**实写后**记录一个 16 个整数的列表。按 `binding.items` 依次记录三物相对初态 `[dx,dy,dz,tilt]`，位移微米、相对初始重力方向的变化为毫度。末四项分别是机器人接触位图、指尖位图、原支撑位图和名义谓词位图。物体 i 占位 `1<<i`，左、右指分别占 `1<<(2*i)`、`2<<(2*i)`，谓词位按 `generate` 返回的 `atoms` 顺序。无关物擦碰和持续碰撞不同，`low_impact` 仍有位移和倾斜限制；它不是取消物理要求的成功率。
3. 用可信单调时钟记录控制窗口总墙钟（含相机、等待、宿主与物理）和其中实际阻塞的模型等待，整数纳秒。模拟时间由真实推进读出，整数微秒。等待不是墙钟减模拟时间，后者可为负。不要把独立回放时间混入执行窗口。

```python
# 在可信宿主内，run_one 为你提供的物理测量函数，不是本包中的模型。
from pathlib import Path
import pairs
book = pairs.load(CATALOG)
reg = pairs.registration(book, ACTOR, ['400-00'])
assert pairs.digest(reg) == COMMITMENT  # 外部预先保管的承诺
rows = []
for job in reg['jobs']:
    # 先按 job['key'] 核销。策略不接收 job；宿主独立记录屏幕和信号。
    actual = run_one(job)
    rows.append(pairs.record(job, screen=actual.screen, signals=actual.signals,
                             sim_us=actual.sim_us, wall_ns=actual.wall_ns, wait_ns=actual.wait_ns))
ledger = {'registration': reg, 'records': rows}
pairs.save(Path('receipts.json'), ledger)
# 另由可信核收方检查测量原件后独立记录 pairs.digest(ledger) 为 SEAL。
```

```sh
python -B -I -S pairs.py --pin CATALOG --pair 400-00 score receipts.json --actor ACTOR --commitment COMMITMENT --seal SEAL > report.json
```

`axes` 按对照分别列统计，不混排不同动作长度。`signature` 的两位按两条指令顺序，各自表示实际满足哪一条严格条件。`01` 两条都做对；`10` 都做反；`00`、`11` 两次只实现同一条；`?` 两条都不满足，不能猜测意图。`assigned` 才是成绩，`swapped_read_only` 是同一记录按另一要求解释。`both_relation` 不等于 `both`。`inventory.meanings` 用单次移动的（移动物、参照）及双次移动的（先、后、参照）分别去重，不随起点或工作面数量增加。`graphs` 是工作面与无序三物组合，不是房间数。`certified=false` 表示本工具能拒绝数据错配，不能单凭第三方自签数据认证真实执行。物理成功、语言理解和训练经历之间不能直接画等号。
