# 过程四联 · 给评测端，不给策略

Python 3.10+ 标准库。从独立渠道核对 ZIP 的 SHA-256 后再解压。在解压目录执行：

```sh
python -B -I -S vla_diag_process_quartets.py --pin CATALOG_PIN list
EXAMPLES
python -B -I -S vla_diag_process_quartets.py --pin CATALOG_PIN export 438-00 private-input
```

`410` 是 A 一触、A 两触、B 一触、B 两触；`438` 是 A 低、A 高、B 低、B 高，低/高为相对于物体初始位置抬高 6/12 cm。先导示例来自物理资格控制，每组四条正确控制和**一条**静止对照。静止虽然满足区域目标，仍未完成任一过程要求。`export` 新建目录，写入 4 份 BDDL 和 `bindings.json`。按文件名 0–3 依次执行，文件、身份、摘要、掩码和几何信息不能给策略。

## 自己接入

对每个角色，用清单中的同一 seed 独立复位及 30 拍中性稳定。必须用原协议生成交接证据（初态轨迹摘要、最终状态、双图、分割、可见像素）；只接受实测 `screen` 摘要与该组一致的交接，不可把清单值直接当实测值。只给策略文字、双图和允许的本体；20 Hz 原尺度七维 OSC，280 拍，不用原生完成信号早停。此包不含仿真器或动作执行，完整采集协议参见仓库 `docs/vla_diag_rua_start.md`、410 与 438 资格目录。

每拍执行后由可信宿主按下面 7 段拼接 18 个整数：

1. A、B、旁物的 `dx,dy,dz,angle`，相对各自初态，微米与毫度；完整四元数最小转角。
2. 机器人接触掩码；每物一位，A 最低位。
3. 指端接触；每物两位（左 1，右 2）。
4. 原支撑面接触掩码。
5. 三物名义区域谓词掩码。
6. 物间有接触为 1，否则 0。
7. TCP 高于初态最高碰撞顶的微米数。**410 仅取 A、B；438 取全部三物。**

仿照示例的 `active` 子对象单独写 `receipt.json`。`catalog` 为清单摘要，`group` 为组名，`actor` 为统一策略与配置摘要；`rows` 必须按序恰好四条，每条包含对应的 `binding`、相同 `actor`、`sim_us=14000000`、`signals`。对 `json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode('ascii')` 做 SHA-256 得到记录摘要。由评测者独立保存与提供 `RECEIPT_PIN` 和 `ACTOR_PIN`。

```sh
python -B -I -S vla_diag_process_quartets.py --pin CATALOG_PIN score 438-00 receipt.json RECEIPT_PIN ACTOR_PIN
```

`strict` 是四题中实际按本题做对的数量。`completed` 表示轨迹严格做成了哪一题，`null` 不能直接解释为不懂语言。`nominal20` 仅看最后 20 拍原生区域。两种任务分别报告。核对摘要防止错配，不证明信号真伪、回放或持有者身份；宿主应另验实际交付和独立物理回放，不把示例或自报信号算作模型成绩。
