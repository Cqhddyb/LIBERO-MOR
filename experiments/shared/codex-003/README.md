# Phase 3 · LIBERO 位置匹配组的物理核验

[计划和结果](../2026-12-16-codex-003-physics.md) · [阶段路线](../ROADMAP.md) · [输入清单](../codex-002/pending_quartets.csv)

## 复现环境

在独立 Python 3.10 环境运行。使用仓库的 `libero` 源码、固化初态和 `libero_object` BDDL。首轮使用本机已有的标准 LIBERO 资产，`libero/libero/assets` 指向其根目录。需要 `scenes`、`textures`、`stable_hope_objects` 和 `stable_scanned_objects` 等目录。版本与场景、物体 XML 摘要见 [summary.json](summary.json)。摘要只覆盖列出的文件。刻意不提交资产或本机绝对路径。

首轮运行所用主要依赖可在仓库根目录安装。无需模型权重或 GPU。静态初态由 [Gemini 001 解析器](../gemini-001/audit_confounds.py)读取。

```sh
python -m pip install numpy==1.24.3 mujoco==3.4.0 robosuite==1.4.1 scipy==1.13.1 numba==0.60.0 bddl==1.0.1 gym==0.25.2 opencv-python==4.6.0.66 scikit-image==0.25.2 matplotlib==3.10.9 cloudpickle easydict==1.9 pyyaml future tqdm 'setuptools<81'
```

首次设置 `LIBERO_CONFIG_PATH` 到特定于该检出的配置目录，调用 `python scripts/configure_libero.py`。复现使用 `NUMBA_DISABLE_JIT=1`、`OPENBLAS_NUM_THREADS=1`、`OMP_NUM_THREADS=1`。Windows 上 robosuite 1.4.1 从 `robosuite/utils` 加载 `mujoco.dll`。在本次隔离虚拟环境内，将其配置为使用同一 MuJoCo 包中的 DLL 副本，在 robosuite 的 `macros_private.py` 中设置 `MUJOCO_GPU_RENDERING = False`，设置 `MUJOCO_GL=glfw`。所有脚本禁用相机与渲染。

## 顺序与产物

在独立检出中执行以下命令。脚本会更新所在目录中同名的结果。各步骤读取前一步结果以核对初态与交接状态。若在其他环境重跑，先备份已发布的结果，跨平台哈希差异需单独调查。

```sh
python experiments/shared/codex-003/check_layouts.py --smoke
python experiments/shared/codex-003/check_layouts.py
python experiments/shared/codex-003/check_wait.py
python experiments/shared/codex-003/check_approach.py
python experiments/shared/codex-003/verify_approaches.py
```

| 程序 | 检查 | 结果 |
| --- | --- | --- |
| `check_layouts.py` | 原位和交换位从加载起的 10 步运动 | [逐布局](layouts.csv) · [汇总](summary.json) |
| `check_wait.py` | 正式等待逻辑，之后再静置 10 步检查残余运动 | [逐布局](wait_layouts.csv) · [汇总](wait_summary.json) |
| `check_approach.py` | 在第 10 步的交接状态上分别检查 A 和 B 的接近位姿和路径采样 | [逐条件](approaches.csv) · [汇总](approach_summary.json) |
| `verify_approaches.py` | 按三项预登记几何判据对照原始清单重新计数，单列求解器停止原因 | [复核结果](criteria_summary.json) |

布局哈希来自时间、关节位置和速度拼接的连续小端 float64 数组。静置检查以控制时刻为采样点。路径检查比较每帧与起点的碰撞几何体配对。两种采样均可能漏掉帧间接触。接近位姿选择、求解容差与失败处理均见步骤 03 计划。接近检查未执行抓取或放置，脚本使用的物体坐标只用于核验题目可行性。
