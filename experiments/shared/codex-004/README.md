# Phase 3 · 真值闭环可行性

[计划和结果](../2026-12-16-codex-004-closed-loop.md) · [物理准入清单](physical_v1.csv) · [逐条件结果](rollouts.csv) · [分层统计](summary.json)

`physical_v1.csv` 保留原始任务、指令和初态档，新增 `split`、Linux `handover_hash` 和整组 `physics`。`witnessed` 表示四格各存在一条满足本次抓放判据的轨迹。按 `source_task`、`init_index`、`cell` 三列联结。该清单只处理物理准入。策略输入仅可接收其评测协议允许的信息，不能获得真值坐标、目标标签或求解过程。

## 复核已发布数据

在仓库根目录使用 Python 3.10+ 执行。以下两条只需要标准库，按已归档结果重新生成汇总和清单。请保留 Python 断言。

```sh
d=experiments/shared/codex-004
python "$d/verify.py"
python "$d/verify_controls.py"
```

`rollouts.csv` 的帧号从等待后第 1 次动作起算，空值表示 235 步内未记录到。`first_grasp` 表示首个连续三帧双指接触的对象。`held`、`lifted`、`carried` 分别是请求目标满足接触、接触并抬升至少 50 mm、保持这两项且距篮心水平不超过 50 mm 的首帧。`first_in` 与 `first_other_in` 分别记录两个目标首次入篮帧。`ever`、`final` 中 new 为当前请求，old 为另一物体。`source_done` 仅记录原生返回值首次为真。`settled_frames` 是释放阶段起计算的末段连续目标入篮且手指未接触场景物体的帧数。`pass` 要求曾持物到篮口且末段至少 10 帧。

`controls.csv` 分列 `request` 和实际送入控制器的 `commanded`。`opposite` 用同布局另一物体的轨迹重标，`commanded_status` 仍按控制器实际命令计算。请求目标是否入篮看 `requested_in`。看不到事件的空字段只适用于完整窗口。

## 从头复现

按 [003 环境](../codex-003/README.md) 安装版本一致的依赖和资产。Linux 仿真使用原版 robosuite 1.4.1 和 Python 3.10.12。资产需包含场景脚本动态选用的两张纹理 `light-gray-floor-tile.png` 和 `light-gray-plaster.png`。先在 003 的 Windows 环境导出已核对基准向量，再将该文件复制到 Linux 工作目录。向量和截图均不进 Git。

```sh
python experiments/shared/codex-004/audit.py export reference.npz
```

在独立检出运行以下 Bash 命令。为 `GPU` 指定一张空闲的 4090 的 EGL 物理索引。原始相机核验与开发先导保留默认可视化设置。`camera.py` 和 `controls.py` 使用修正后的碰撞几何显示选项。批量物理检查不逐帧渲染。

```sh
set -e
export PYTHONPATH="$PWD" LIBERO_CONFIG_PATH="$PWD/.cache/libero"
export NUMBA_DISABLE_JIT=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export MUJOCO_GL=egl PYOPENGL_PLATFORM=egl CUDA_VISIBLE_DEVICES="${GPU:?}" MUJOCO_EGL_DEVICE_ID="$GPU"
python scripts/configure_libero.py
d=experiments/shared/codex-004
out=$(mktemp -d)
python "$d/audit.py" audit reference.npz
for i in 0 1 2; do python "$d/oracle.py" "$i" "$out/pilot" --pilot; done
head -n1 "$out/pilot/0.csv" > "$d/pilot.csv"
for i in 0 1 2; do tail -n+2 "$out/pilot/$i.csv" >> "$d/pilot.csv"; done
python "$d/camera.py" "$out/clean.png"
for i in {0..9}; do python "$d/oracle.py" "$i" "$out/batch"; done
python "$d/verify.py" --merge "$out/batch"
for i in 0 1 2; do python "$d/controls.py" "$i" "$out/controls"; done
python "$d/verify_controls.py" --merge "$out/controls"
```

物理运行按源任务独立，可按资源并行。先导与全量中的同条件记录必须逐字段相同。跨平台精确哈希可能不同，`audit.py` 对归档基准向量逐元素检查 1e-6 容差。闭环再按本平台通过复核的交接哈希逐次比对。阶段图为手动渲染，未经过评测模型的图像输入变换。
