# RUA：换了写者，动作就一定来自策略吗？

[登记](../2027-01-02-codex-469-rua-action-origin.md) · [自有控制器接口](../../../scripts/vla_diag_rua_action_origin.py) · [四权限宿主](../codex-464-rua-matched-live-fanout/README.md) · [合成反例](probe469.py) · [复算结果](results.json)

**写者是大脑，不代表写入的动作来自大脑的正常输出。** 本例让回退控制器恰好给出和策略一样的动作或委托位。六组人工来源不同，但原宿主看见的提案、授权、交还、实写、相机和人工时钟完全相同。因此需要在可信解码边界留一份独立记录。这个例子不测模型能力，不含真实策略或物理，不能据此推断回退率。独立的[十拍真实编解码器校准](../codex-468-atlas-fast-action-integrity/README.md)说明数值碰撞不只发生在假控制器；**这里仍是八拍协议**，不截断或拼接十拍动作。

```sh
# 仓库根目录，Python 3.10+ 与 NumPy，不需要网络或 GPU
python -B -I scripts/vla_diag_rua.py example origin --text
python -B -I experiments/shared/codex-469-rua-action-origin/probe469.py
python -B -I experiments/shared/codex-469-rua-action-origin/test_origin469.py
```

## 三种不同分母

单组内，35 轮 × 两方 × 四臂 = 280 次提案交付。相同观测只问一次，各方实际调用 102 次，共 204 次；140 个八拍块被选中，140 个未采用。三次终局声明不产生动作。`choice` 是上层回复里的一个字段，不是又调用了 102 次。每组自适应臂均有 18 次技能交还、17 次提前收回，第 18 次交还发生在预算末尾。

| 合成注入 | 发生回退的独立调用 | 回退动作交付 | 回退动作实写 | 回退动作未用 | 17 次接管中含回退的路径 |
|---|---:|---:|---:|---:|---:|
| 正常输出 | 0 | 0 | 0 | 0 | 0 |
| 首个技能提案 | 1 | 4 | 3 | 1 | 1 |
| 只交给直控臂的技能提案 | 1 | 1 | 0 | 1 | 0 |
| 首次接回时的直控提案 | 1 | 3 | 1 | 2 | 1 |
| 首次接回时的委托位 | 1 | 0 | 0 | 0 | 1 |
| 未观测来源 | 未知 | 未知 | 未知 | 未知 | 未知 |

每臂 `writes` 只数实写块。`routing` 只数有决定权的委托位：两个单写者臂均 0，固定臂 18 次开窗，自适应臂 18 次开窗再加实际有权收回的 17 次。`details` 对每次实际提前接管保留开窗决定、前一个技能动作、当前决定和当前直控动作；有一项已知回退就标 `fallback`，否则含未知则标 `unknown`，四项都能确认正常来源才是 `policy`。`changed` 仅比较同一现场两份提案的字节，不能解释为目标移动或获救。`unknown` 是计数，不是零回退；未观测例为 280 次交付和 17 条路径全部未知。

## 接入自己的八拍四权限控制器

1. 组织方从原 464 取得 `reg` 和两端 `workers`。把监测覆盖作为**单独**的预承诺：`frozen = origin.plan(reg, brain=True, motor=True, choice=True)`。若某侧无法从独立运行记录判断来源，将对应项预定为 `False`。不因换监测方案而改变原生键或获得重跑权。
2. 仅在受信的同步控制宿主内调用下列包装器。`receive` 按原问题键和原始应答摘要取**本次已经发生**的解码分支（使用独立可信通道，不能由参赛模型自报）。返回 `(动作来源, 委托位来源)`，值为 `policy` 或 `fallback`；未跟踪的字段必须为 `unknown`，技能没有委托位，始终填 `None`。一旦跟踪，不可在失败时降格为未知。`journal.append_once` 必须按原顺序持久化，断联、重复或未知立即止发。该接口不提供锁或重试。示例仅存内存，不可代作正式持久化。

```python
import vla_diag_rua_action_origin as origin  # scripts/ on the trusted host's module path

plan_pin = origin.pin(frozen)  # commit separately before launch
wrapped = {r: origin.instrument(workers[r], r, frozen, receive, journal.append_once)
           for r in ('brain', 'motor')}
# Pass wrapped in place of workers in the original, independently authorized host.
# After the host closes, preserve its full trace and these records together:
evidence = dict(plan=plan_pin, trace=trace, events=journal.read_all())
seal = origin.pin(evidence)  # independently retain this value outside the submitted file
```

3. 来源记录与解码同处原时限内，不调整原 120 秒预算。原问题、回复、写者、块和每拍 28 字节分别绑定。丢件、额外终局动作、错误角色、改动作、串单和承诺不符均拒绝。未跟踪不等于允许缺件。`pin` 和 `seal` 都是原宿主的规范 JSON SHA-256；不能用提交文件自己提供的摘要证明身份。组织方仍须独立认证进程、原始解码记录、实写和回放。

```sh
python -B -I scripts/vla_diag_rua.py origin-score \
  --plan origin-plan.json --pin "$PLAN_PIN" --evidence origin-ledger.json --seal "$SEAL" \
  --out new-origin-report.json --text
```

4. 这是来源审计，不扣减或改写原任务成绩。实测必须另核原裁判和回放。回退实际发生就计入原预算，不能用另一方的提案事后替换。没有独立监测的历史轨迹，不能凭实写、交还状态、成功与否补造来源。
