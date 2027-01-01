# RUA 提举四联：交还时手里有东西吗？ / Loaded hand-back

[事前设计](../2027-01-01-codex-439-rua-loaded-handback.md) · [策略输入与示例](../../../docs/vla_diag_rua_start.md) · [物理资格与严格/宽松定义](../codex-438-atlas-lift-return/README.md) · [入口](../../../scripts/vla_diag_rua_lift.py) · [运行层](../../../scripts/vla_diag_rua_lift_runtime.py)

**技能交还不等于上层接手，更不等于物体还在手里。** 每个技能动作块结束立即交还。下一块可能仍委托，也可能没有预算。只有下一拍真的由上层发出时，才有技能转直控。交还拍末，目标相对初始高出 10 mm 以上、双指均接触目标且脱离原支撑，记作带载接手。`not_loaded_next` 表示下一拍不再满足这三个条件；正常放回也可能发生这种变化。判定高处失去双指另看 `first_high_loss`。全程按 20 Hz 拍末采样。

## 跑自己的策略 / Evaluate a trusted adapter

同一批内四条一组，必须交齐。每题只有文字、两张同拍 RGB 和三个本体字段。返回 `float32[H,7]` 连续 OSC，或由上层返回 `None` 委托本块；技能不可再委托。每个块都归还权限。`H` 为 1–20 中整除 280 的整数。每轮上层和技能分属两个独立本地进程。使用原始同拍传感包、相同缓存；交付时按实际写入的七个 `float32` 值比对字节。工作进程不是安全沙箱，勿执行不可信文件。

- 注册和复算只需 Python 3.10+ 标准库；实际仿真使用 [403 本机配置](../codex-403-atlas-paired-hybrid-host/README.md)（Windows、Python 3.10.22、MuJoCo 3.4.0、GLFW、无 CUDA）。只在私有永久账本上运行。开始前连续三次可用 RAM >11 GiB，逐次要求 >8 GiB、私盘 >20 GiB，`STOP` 阻止后续派发。不得更换账本以重试。
- `list` 只列合格组。`CONFIG` 为适配器外部配置的 SHA-256，若用单一外部资源，可将该值设为此文件字节摘要，并在 `preflight` 和 `run` 中另传 `--asset FILE` 复核。其他依赖由组织者另验。`freeze` 和 `score` 不运行策略。**只有 `run` 进行实际物理执行**。启动前保存 `PIN`，执行完另存 `SEAL`。省略所有 `--skill` 即仅直控。`--all` 可以代替逐个指定 `--quartet`。

```sh
S=scripts/vla_diag_rua_lift.py
python -B -I -S "$S" list
python -B -I -S "$S" freeze --quartet 438-00 --chunk 10 --upper brain.py --skill motor.py --config CONFIG --plan new.json
python -B -I -S "$S" preflight --plan new.json --pin PIN --upper brain.py --skill motor.py --store PRIVATE
python -B -I "$S" run --plan new.json --pin PIN --upper brain.py --skill motor.py --store PRIVATE
python -B -I -S "$S" score --plan new.json --pin PIN --evidence PRIVATE/batch-PIN/evidence.json --seal SEAL
```

- `card.matrix` 行是请求的 A 低、A 高、B 低、B 高；列为实际严格完成这四种要求之一或未严格完成任何一题。`wrong_instruction` 只计确实做成了另一条指令，不从普通失败猜测模型意图。`card.episodes` 每个数是满足该条件的局数，例如 `grasped` 是至少有一段有效夹持的局数，`high_loss` 是出现过高处失持的局数。具体拍数见 `rows[].grade`。`nominal20` 仅说明原生区域谓词成立。
- `transport.wait_ns` 计策略 IPC 往返，`camera_ns` 计取图，`other_ns` 为剩余环内时间；三者相加才是 `wall_ns`。`sim_ns` 单列。等待期间不推进，墙钟和模拟时间不可相加，也不是部署节拍。初始化与独立回放不计入策略环。首图来自第一次实际取图，不补拍；若失败，保留已存在的 `first.json` 和批次占位，不能复用键。缺少任何一题、控制块、回放或交还凭证，整个批次不得报分。

## 校准设计，不是新模型

[控制器模板](controller.py)按指令中的物体名和高度检索一个固定动作序列。仅使用 `438-09` 的四段已验证开发动作，控制器不接收任何物体真值，也不根据图像或反馈纠错。`438-05` 同布局换工作面。D 全程直控，H 前 15 个动作块委托、在第 151 拍接手，F 仅把 H 的第 151–160 拍夹爪改为打开；不是宿主悄悄改写策略动作。三路都必须忠实传输各自提案。检查 D/H 逐块包、实写、物理状态和接触是否匹配；H/F 单独核验握持故障之前的物理前缀和第 151 拍决策输入。若前缀不符，不能作配对因果解释。

仓库不含原始动作带。下面的单元测试完全使用人工信号，最后一条需要 NumPy 并在临时目录中使用合成命令检查真实工作进程协议。它们不请求任何任务或仿真器。

```sh
D=experiments/shared/codex-439-rua-loaded-handback
python -B -I -S "$D/test439.py"
python -B -I "$D/test_transport439.py"
```

## 实测：动作传输一致，但 8 次接手没有一次带载

[实际结果](report.json) · [D](direct.json.gz) · [H](hybrid.json.gz) · [F](fault.json.gz) · [12 键与计划](release.json)

| 路线（各 4 局） | 技能交还 | 下一拍转直控 | 其中带载 | 双指夹稳 | 严格 / 宽松 | 名义末窗 | 取图 / 请求 | 环内墙钟 / 模拟秒 | 策略 IPC 秒 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| D 全直控 | 0 | 0 | — | 0 | 0 / 0 | 4 | 224 / 224 | 23.373 / 56 | 0.171 |
| H 委托再接手 | 60 | 4 | 0 | 0 | 0 / 0 | 4 | 224 / 344 | 23.095 / 56 | 0.235 |
| F 接手后误开 | 60 | 4 | 0 | 0 | 0 / 0 | 4 | 224 / 344 | 24.514 / 56 | 0.245 |

12 条实际锁步执行、3,360 拍、12 条异进程无图回放。D 和 H 每题的决策包、动作、原始物理和接触摘要、逐拍信号均相同。H 与 F 前 150 拍物理过程及接手输入一致，全程仅第 151–160 拍夹爪动作不同。两路各 60 次交还中 56 次紧接着又委托，4 次真正切到直控。缓存减少了重复请求，不能从三路累计时间推断加速百分比。

**这个实验没有识别到带载交还的故障效应。** 12 条中每条的全部 `signals[t][12]` 都是 0，机械臂甚至没有触到任何受监控物体。故障投在空手上；既不能说“打开夹爪没影响”，也不能把 0/4 归因于交还。每条的名义末窗却成立。机械臂是否接触物品属于实际任务过程，与代理是否发出某个动作是两件事。这里一个起点、四条指令、三个控制条件，不是 12 个任务或三个新模型。

```sh
python -B -I -S "$D/handback439.py" --verify ca8d4bbb4a434b7a89269543cfcf2cbd8380bc2cf7c6d68842f70a5d17f89cea
```
