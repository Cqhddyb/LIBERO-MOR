# 交还后半秒，物体还在手里吗？

[使用自己的策略](../codex-439-rua-loaded-handback/README.md) · [带载对照](../codex-441-rua-grip-fallback/README.md) · [计算程序](../../../scripts/vla_diag_rua_load_window.py) · [五份示例的完整卡](card.json)

**先问有没有接手的机会，再问接手后发生了什么。** 适用于原生 439 提举锁步批次。先验证完整原生收据，不接受手填计数或部分指令。只读，Python 3.10+ 标准库。无需原始图像、动作带、GPU 或模拟器。

```sh
python -B -I -S scripts/vla_diag_rua_load_window.py --example --expect ea2e6c1f127778801b336cf4e79e86cab88a8e8d13eaccde1cc68eeaac0840bf
python -B -I -S scripts/vla_diag_rua_load_window.py --batch new.json PIN PRIVATE/batch-PIN/evidence.json SEAL --out windows.json
```

`PIN` 和 `SEAL` 分别从注册与完整执行单独保留。第二条只打印简表并新建逐事件 JSON；没有证据的局不能用零替代。提交者本地重判不提供官方认证。

| 已封示例 | 交还 | 实切上层 | 带载且可观测 10 拍 | 第 1 拍高处失持 | 10 拍内高处失持 |
|---|---:|---:|---:|---:|---:|
| 439 D 直控 | 0 | 0 | 0 | 不适用 | 不适用 |
| 439 H 委托再接手 | 60 | 4 | 0 | 不适用 | 不适用 |
| 439 F 跨面误开 | 60 | 4 | 0 | 不适用 | 不适用 |
| 441 K 保持夹爪 | 60 | 4 | 4 | 0/4 | 0/4 |
| 441 O 打开夹爪 | 60 | 4 | 4 | 0/4 | 4/4 |

- `returned` 为技能块交还，`switched` 只算下一块切到直控。`not_loaded_target` 表示没有证据说明此时目标已带载，不是“确定手里什么都没有”。带载要求目标双指接触、离开原支撑且高于初位 10 mm。
- 从接手第一拍起看 10 拍，即 **0.5 秒模拟时间**。不足 10 拍或期间再次委托的归为观察不完整；报告 `censored` 数量和其中已经见到的失持，不纳入完整窗分母。短直控策略的可观测机会可能系统性较少，不能单看率排名。
- 完整窗按首次离开带载状态分为重新接触支撑面 `supported`、无支撑但已降至近桌 `near_table`、无支撑且仍高于 10 mm 丢失双指 `high_loss`，否则 `still_loaded`。仅高处失持分为第 1 拍 `immediate`、第 2–10 拍 `delayed`。回到支撑面未必是主动放回，保持夹持也不是任务完成；任务分以原生裁判为准。
- `all_events` 保留每次机会，`first_per_episode` 每局只取第一次带载切换，哪怕它未观测满 10 拍也不跳到下一次。`high_loss_rate` 分母 `observed` 为零时输出 `null`。逐局 `rows` 给出原拍号、相对接手偏移和截断原因。

这是在看到 441 后设计的诊断项。表中结果是实现核对，不是独立验证；四个机会来自一个已知起点，不能外推为某模型的安全概率或真实部署表现。
