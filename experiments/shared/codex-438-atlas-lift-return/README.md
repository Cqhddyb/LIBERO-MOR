# 举起 6 厘米还是 12 厘米？放回原位的过程题

[登记与一次性许可](../2027-01-01-codex-438-atlas-lift-return.md) · [生成器与标准裁判](../../../scripts/vla_diag_atlas_lift_return.py) · [独立区间裁判](audit438.py) · [计划](plan.json)

同一初态，A 或 B × 6 或 12 厘米，共四条指令。只换文字，连 BDDL 目标都不换。例：

> grasp only the butter and lift it straight up by six centimeters hold it there for at least one second then lower it back to its original place release it and withdraw the hand without disturbing anything else

**为什么需要整段执行？** 抓起、放回和完全不动都可能满足原物留在原区。只读终态会让不执行的策略过关。只看最大高度又会把掠过当成悬停，甚至把举得更高当成两个高度都做对。针对每条实写，换另外三条指令只重新判分，不增加执行数。控制器使用初始几何和末端反馈，属于**资格控制而非模型成绩**。

## 评测端契约

- 20 Hz，30 拍中性复位，随后 280 拍，每拍结束时记录。前视两候选物各至少 12 像素；四个角色的复位、双视角 RGB、分割和可见计数必须相同。只读现有结果不需要模拟器。
- `generate(index, role)` 返回裁判用元数据和生成的 BDDL，`role = 0,1,2,3` 分别对应 A 低、A 高、B 低、B 高。**不能把元数据、分割、物体坐标或判分信号给策略**。`score(rows, role)` 输入可信主机采集的完整信号，不接受策略自报完成。
- 每行前 12 个整数字段为 A、B、瓷杯分别相对初态的 `dx,dy,dz`（微米）和完整转角（毫度）；然后为机器人触物掩码、双指掩码、原支撑掩码、原生区域掩码、物间接触标志、末端相对三物初始最高面的高度（微米）。物体依次从最低位编码，双指每物两位，其余每物一位。仅检查拍末，不能排除亚拍接触。
- 目标连续双指接触三拍后，从下一拍起要求至少 20 拍双指夹持、无支撑、相对初高落在指定值 ±15 mm；同段夹持要降至距原高度 10 mm 内。全程不得超过目标高度 +15 mm、横移 20 mm 或旋转 20°；高于 10 mm 时丢失双指不合格。最后 20 拍目标三维偏移 ≤15 mm、转角 ≤15°，三物都在原支撑上、无机器人触物、末端净空 ≥50 mm。
- 旁物全程位移 ≤5 mm、转角 ≤5°、保持支撑且三物不互碰。严格限一段有效夹持、无旁触。宽松允许近桌重抓与累计最多两拍低影响旁触，不豁免任何高空失持。`grips` 只计连续至少三拍的双指接触段，不等于全部尝试。`first_done` 和 `lost_after_done` 跟踪同次回落之后的无接触归位窗口，安全违规另计，不能用完成里程碑替代 `strict`。

## 无 GPU 复核

在仓库根目录，Python 3.10+ 标准库。`control438.py` 是组织者单发入口，**不要用于复核**。独立读者按连续区间切分夹持和归位，标准读者逐拍累积。核对的是公开信号和回放承诺，不是再次实写；外部复核者没有私有动作带。

```sh
D=experiments/shared/codex-438-atlas-lift-return
python -B -I -S "$D/test438.py"
python -B -I -S "$D/test_intervals438.py"
```

[四组先导](pilot.json.gz) 中 20 次实写均通过独立进程回放，16/16 本题严格通过，0/48 换题通过。4/4 静止对照通过名义末窗，0/4 通过任一过程要求。这是可达性证明，不能视为模型成功率。

```sh
python -B -I -S "$D/report438.py" --pilot-only --expect f8cb4c0f1e37e3a80f436b03cbfd250a1a15033bf5420e320acd802f66a0abe3
```
