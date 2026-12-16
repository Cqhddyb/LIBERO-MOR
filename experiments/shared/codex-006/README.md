# Codex 006 · 两种策略在四格配对任务中的行为

[实验登记与结果](../2026-12-16-codex-006-model-pilot.md) · [物理准入清单](../codex-004/physical_v1.csv) · [诊断合计](combined.json) · [跨平台差异](controls.json)

## 从已发布记录复核

在仓库根目录使用 Python 3.10+，保留断言。两条命令只需标准库。第一个脚本重建开发汇总，第二个脚本检查两模型、同一布局内两条指令的配对条件与预定卡号，重新生成分批结果、合计和复跑差异。运行后用 Git 核对是否与发布版一致。

```sh
d=experiments/shared/codex-006
python "$d/summarize.py"
python "$d/verify_batch.py"
git diff --exit-code -- "$d"
```

| 目录 | 来源 | 条数 | 用途 |
| --- | --- | ---: | --- |
| [pilot](pilot/) | 4090，开发任务 0，初态 0 | 8 | 管线检查 |
| [repeat4090](repeat4090/) 和 [repeat5090](repeat5090/) | 同一开发四格，各模型独立进程 | 各 8 | 分开检查复现性 |
| [diagnostic](diagnostic/) | 5090，诊断任务 3 至 6，初态 0 至 1 | 64 | 主批 |
| [extension](extension/) | 5090，相同任务，初态 2 至 9 | 256 | 扩展批 |

每个文件名由模型、源任务字典序编号和初态索引组成。每文件对应一个四格。原位 `original_A` 要求抓源任务物体 A，`original_B` 改为要求候选物体 B。`swapped_A` 和 `swapped_B` 在交换两物初始 XY 后执行同样的指令。四格共享随机种子。首帧哈希依次为外部相机、腕部相机、末端位置、姿态、夹爪关节。它们记录环境输出，模型实际消费的字段随适配器而异。INTACT-zero 使用双视角及固定的源任务标识。SmolVLA 还使用本体反馈和语言。

`first_grasp` 取连续三帧双指接触同一物体的首次检测。`none` 表示未检测到这类抓取。`t_new` 与 `t_old` 分别表示请求物与另一个候选物首次入篮步数，起点为等待后第一步。`stable` 需要末尾至少十步请求物持续在篮内且夹爪未接触场景物体。`source_done` 只反映原任务 A。`delta` 写在同布局的 B 记录中，是与 A 请求的动作最大绝对差。`both_first_correct` 要求两次首抓依次为 A、B。`both_stable` 要求两次各自目标稳定入篮。两个量分别统计。`controls.json` 逐条件列出相对开发原始记录有变化的字段，空列表表示逐字段相同。

## 从模型重跑

按 [004 环境](../codex-004/README.md) 准备 LIBERO 资产、原始初态和 `reference.npz`。使用 Linux、CUDA 推理和 NVIDIA EGL，双视角 256×256。物理依赖为 NumPy 1.24.3、SciPy 1.13.1、MuJoCo 3.4.0、robosuite 1.4.1、Numba 0.60.0、opencv-python 4.6.0.66。推理使用 PyTorch 2.11.0+cu130、torchvision 0.26.0+cu130、LeRobot 0.4.4、Transformers 4.53.2。4090 使用 Python 3.10.12。5090 上 INTACT-zero 和 SmolVLA 分别使用 3.10.6 和 3.10.22。解释器与包均须能在相应进程内找到。SmolVLA 的 Gymnasium 1.4.0 在本机 Python 3.10.6 导入失败。

将 `ROBODIAG_MODELS` 设为本地模型根目录。准备 `checkpoints/intact_zero/l16d_aug_100k.pt`、`repos/INTACT-zero-6bed47a/junhanpro/Libero/MD/`、`checkpoints/smolvla_libero/` 下完整 `lerobot/smolvla_libero` 权重和处理器，以及 `HF_HOME` 下 `HuggingFaceTB/SmolVLM2-500M-Video-Instruct` 的分词器。权重哈希见 [evaluate.py](evaluate.py)。

下例在一个独立输出目录运行单个诊断组。将 `PY_INTACT` 和 `PY_SMOL` 设为相应解释器。按需在八张卡各启动相同的循环，g 取 0 到 7，起始偏移取 0、2、4、6、8。主批用 0，扩展批用其余偏移。开发复跑均指定任务 0 和初态 0。每个输出文件以独占方式创建。

```sh
set -e
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}" LIBERO_CONFIG_PATH="$PWD/.cache/libero"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
export PYTHONNOUSERSITE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMBA_DISABLE_JIT=1
export MUJOCO_GL=egl PYOPENGL_PLATFORM=egl CUDA_DEVICE_ORDER=PCI_BUS_ID
"$PY_INTACT" scripts/configure_libero.py
d=experiments/shared/codex-006
out=$(mktemp -d)
g=0
offset=0
export CUDA_VISIBLE_DEVICES="$g" MUJOCO_EGL_DEVICE_ID="$g"
task=$((3+g/2))
idx=$((offset+g%2))
"$PY_INTACT" "$d/evaluate.py" intact "$task" "$idx" "$out" reference.npz
"$PY_SMOL" "$d/evaluate.py" smol "$task" "$idx" "$out" reference.npz
```

主批和扩展批的 40 组共享四个源任务。不同卡或运行环境下，物理状态末位、动作和放置事件可能不同。配对比较始终在本组内完成。公开结果保留事件和摘要，无法仅凭哈希重建完整轨迹。首抓事件的人工校准及其他模型的验证仍待完成。
