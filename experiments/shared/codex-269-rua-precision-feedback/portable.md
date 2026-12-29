# 反馈是否挽回了接口损失？ / Did feedback restore a lost success?

Python 3.10+，只用标准库。离线读本地文件，不发动作、不加载模型、不上传结果。

## 1. 复核固定技能参考 / Check the included controls

在解压后的根目录下执行：

```sh
python -B -I -S codex-269-rua-precision-feedback/independent269.py
```

正确卡片的规范 SHA-256 为 `2833e23b12854c2f6b18e026edd2e5e66b147391d5553f67af2416f72bd8bb23`。检查的是既有物理凭证，不是从头跑仿真。开发、迁移分开；两档精度共用同一套连续参考，不相加。迁移组每档同为 48/64，逐条也未翻转；没有可挽回的损失，所以条件恢复率是 `null`，不是 0% 或 100%。

## 2. 接你自己的执行器 / Compare your own host

1. 先固定每个请求的起点、目标、种子、控制器、输入权限、技能路径、交还时刻、步数和判据。为每条路径取唯一 ID。将这些 ID 按顺序放到 `ids.json`，例如 `["a","b","c"]`。保存下方 `freeze` 打出的摘要。正式评测请另存实际实验配置的承诺；本命令只绑定 ID 及顺序。
2. 每个请求都要三份真实、配对的测量：`reference` 连续接口 + 实时控制器；`frozen` 使用参考的**编码前**原始请求带经待测接口发出；`feedback` 保持待测接口，但由同一控制器依据当前观测发出新请求。三者接受同一个执行端扰动，不能把原始动作再处理两次。另核实际解码和执行动作；不要把夹爪规则变更混进运动精度对照。
3. 将一个预先约定的好事件（如严格成功）按下例写入 `outcomes.json`。每项必须是布尔值。若失败是指缺测、未知或脚本出错，不得填 `false`。每档精度、不同控制器、不同判据各算一份。

```sh
python -B -I -S check_feedback.py freeze ids.json
python -B -I -S check_feedback.py compare ids.json outcomes.json --pin SAVED_SHA256
```

```json
{
  "a": {"reference": true, "frozen": false, "feedback": true},
  "b": {"reference": true, "frozen": true, "feedback": false},
  "c": {"reference": false, "frozen": false, "feedback": true}
}
```

**以上三行是合成示例。** `101` 是冻结后丢失、反馈后恢复；`110` 是仅反馈时丢失；`001` 只是相对两个对照多一次成功，不能算作挽回参考成功。条件恢复率 `101 / (100 + 101)`，此处的三位数指对应模式的计数。始终同时报告原始成功数和反向翻转。

Freeze the ordered request IDs before collection. Keep the controller, routing decisions, episode budget, information access, layout, user goal and evaluator matched. Change transport, then compare reusing reference requests with generating requests from current observations. Use **pre-transport** requests, not commands with a fault already applied. Provide one independently measured Boolean event per arm and request. Missing trials are not failures. The counter rejects incomplete or duplicate keys; it cannot authenticate external observations, establish causality or certify a simulator. The example above is synthetic, not part of the reference panel.
