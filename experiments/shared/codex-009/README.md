# 单卡可抢占训练

[实验登记与结果](../2026-12-17-codex-009-resume.md) · [中断对照](result.json) · [暂停和续跑](live.json)

适用于 Linux、单机单进程、单张已获分配的 GPU。代码分成训练进程内的 [checkpoint.py](checkpoint.py) 和训练进程外的 [standby.py](standby.py)。[check.py](check.py) 给出完整的 PyTorch 训练接入示例。现有机器人评测脚本保持原样。

## 训练端接入

1. 每个实验使用独立且可持久化的检查点目录。在 `writer(folder, config)` 内调用 `store.load()`。配置应包含模型与数据版本、代码版本、种子、批次、梯度累积、精度和优化器配置。只载入自己生成的文件。先构造模型、优化器及调度器，再用 `restore` 恢复并在下一次采样之前还原数据进度。新任务保存第 0 步。
2. 在主线程创建 `StopRequest()`。SIGTERM 和 SIGUSR1 只设置退出标志。检查标志时，确保当前梯度累积、优化器更新和调度器更新已经完成。用 `capture` 保存参数、优化器、调度器、可选混合精度 scaler、下一批位置及 Python、NumPy、PyTorch CPU 和单卡 CUDA 随机数状态。数据排列、独立随机数生成器、EMA 和其他自定义状态由训练端显式放入 `cursor`，仅使用张量和基础类型。多进程预取不能只保存已请求的样本序号。
3. 平时按训练耗时和落盘成本周期保存，最后一步也要保存。`store.save` 仅接受递增步数。收到退出通知时保存未提交的完整进度并以 75 退出。正常完成返回 0，其他错误保留失败状态。强制终止时回到最近一次完整提交，期间尚未提交的更新会重算。
4. 文件以 SHA-256 校验，先写临时文件并执行 `fsync`，再在同一目录原子改名。保留两代已提交文件。预留至少三份检查点和额外日志的空间。最新文件校验失败时回退，全损坏或运行配置不一致时停止。使用支持 `flock`、原子改名和目录同步的文件系统。尚未验证跨节点共享盘、多卡分片和混合精度训练。

## 调度和让卡

在允许自行调度的分配内，以已授权 GPU 的 UUID 启动等待器。实际子命令直接调用已经接入上述协议的单进程训练入口。例子中 `GPU_UUID`、`RUN_DIR` 和 `TRAIN_ENTRY` 由任务设置。

```sh
python experiments/shared/codex-009/standby.py --gpu "$GPU_UUID" --hold "$RUN_DIR/HOLD" -- python "$TRAIN_ENTRY" --run-dir "$RUN_DIR"
```

- 等待器不导入 PyTorch。每 60 秒检查一次，连续三次无计算进程、已用显存不超过 256 MiB 且利用率低于 5% 方可启动。设备不可见、查询失败或存在 `HOLD` 文件时保持等待。人工暂停或资源管理方要求让卡时，可在对应任务目录创建 `HOLD`，重新获准后移除。
- 运行时每 5 秒检查其他计算进程和暂停文件。发现冲突只向自己的子进程发送 SIGTERM，20 秒未退出才终止该子进程。等待器不占用显存。冷却 300 秒后重新检查空闲条件。若出现明确的资源分配通知，以通知为准，空闲探测无法识别尚未启动的预约。
- 训练返回 75、收到 SIGTERM 或 SIGKILL 时重新等待。普通训练错误直接停止。累计 3 次来源不明的 SIGKILL 后退出 137，排查内存或分配问题。等待器本身收到 SIGTERM 或 SIGINT 时也请求训练退出并结束，避免在分配被收回后重启。若等待器和训练一起被清理，需在再次获准后由外部调度器或操作者重新启动同一命令，保留原目录。主机被回收时，本地临时盘可能不再可用。

## 复核命令

在已确认空闲的单张 GPU 上执行，使用新的输出目录。控制训练和中断训练只用合成数据，信号仅发往测试进程。集成测试使用独立的临时暂停文件以模拟高优先级任务的让卡通知。该测试有缩短的计时，并用已发布的 5090 对照逐步比较损失，跨设备或软件版本可能出现数值差异。

```sh
d=experiments/shared/codex-009
out=$(mktemp -d)
python -B "$d/test_standby.py" -v
CUDA_VISIBLE_DEVICES="$GPU_UUID" python -B "$d/check.py" --device cuda --output "$out/result.json"
python -B "$d/check_standby.py" --gpu "$GPU_UUID" --output "$out/live.json"
```

步骤 01 的 `result.json` 使用提交 `de14c9f` 中的 `check.py`。步骤 02 为它添加测试回调，因此两个报告的源码哈希不同。
