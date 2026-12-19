# Claude 002 · pi0-fast 接口门禁、开发四格与阶段 5/6 正式诊断电池（五模型跨范式并表）

## 2026-12-19T16:15:00+08:00 | Claude | 步骤 01–02 | 计划

- **同步与冲突检查** 已同步 `origin/v2-dev@e10c7c6`（`claude-001` 已补齐 `π0.5` 正式 256 条轨迹并统一四哨兵计分表），完整审阅 `codex-002` 至 `022`、`gemini-001`、`claude-001`、`artifacts/model_io_contracts.json` 及 `ROADMAP.md`。远端无其他活动分支或并发提交。所有新脚本、单测与紧凑公开产物仅写入独立目录 `experiments/shared/claude-002/`；计算节点使用私有工作目录及私有版本锁定虚拟环境覆盖层（不安装或修改任何共享环境）。留出集任务 **7–9（`orange_juice`、`salad_dressing`、`tomato_sauce`，`split=reserved`）继续严格封存（零读取、零渲染、零运行）**。
- **目的** 引入同属 OpenPI PaliGemma 家族、但采用 **FAST 离散自回归动作分词 + 8D 离散本体前缀输入** 的因果配对模型 **`pi0-fast`（`pi0_fast_libero`，`artifacts/model_io_contracts.json` `pair_1_fm_vs_ar`）**，在与 `claude-001` 完全一致的冻结诊断协议下完成五模型（`INTACT-zero`、`SmolVLA`、`OpenVLA-OFT`、`π0.5`、`pi0-fast`）同口径评测，回答三个核心问题：
  1. **同源骨干下的动作与本体机制对照（阶段 5，`160` 条 `E0` = `40` 个 2×2 四格）**：在同为 OpenPI PaliGemma VLM + LIBERO 微调的前提下，零本体连续流匹配 `π0.5` 表现为原布局双指令 `40/40` 首抓正确、`7` 组 `ABAB`（真视觉定位）与 `9` 组 `ABBA`（检索原槽）、`0` 组 `AABB`；换成消费 8D 离散本体前缀（`Task: ..., State: ...`）且以 FAST DCT 离散词元自回归解码动作的 `pi0-fast` 后，其反事实语言跟随、换位视觉定位（`ABAB`）与原槽/固定槽退化（`ABBA` / `AABB`）如何变化？
  2. **阶段接管分解与有本体静态脱手恢复（阶段 6 核心电池，`48` 条件 × `E0 / E1 / E4-static`）**：在任务 `3–6 × 初态 0–2 × 4 格` 上，对比 `pi0-fast` 的自然执行 `E0`（280 步）、第 36 步接近接管 `E1`（244 步）与第 110–130 步静态原地脱手并重置队列 `E4-static`（235 步），检验显式 8D 本体输入与 `extra_delta_transform=true`（`AbsoluteActions`）是否改善 `E4-static` 脱手重抓（尤其 `π0.5` 仅 `7/24` 的 `Slot_B`）或改变达标后悬停保持率（`strict20` vs `endpoint_strict_loss`）。
  3. **五模型跨范式统一横表**：在不重跑旧模型的前提下，与 `claude-001` 已通过纯 CPU 物理回放复核的四哨兵结果合成为五模型 `E0-160`（共 `800` 条轨迹）与 `Core-48`（四有语言 VLA 共 `576` 条核心探针轨迹）同口径对照表。
- **设置**
  - **模型契约**：严格遵照 `artifacts/model_io_contracts.json`（`model_id="pi0_fast"`）与 `libero/libero/benchmark/vla_adapters.py` 冻结契约：
    - 代码与权重：OpenPI `215abfb`（源码归档 SHA-256 `01abd076…`），官方 `pi0_fast_libero` 检查点（公开标识 `gs://openpi-assets/checkpoints/pi0_fast_libero`，`norm_stats.json` SHA-256 `4ece6c43…`，`params/_METADATA` SHA-256 `862056bf…`，`params/manifest.ocdbt` SHA-256 `ad3c9e22…`），PaliGemma 分词器 SHA-256 `8986bb4f…`，`physical-intelligence/fast` 动作分词器版本 `ec4d7aa71691cac0b8bed6942be45684db2110f4`。
    - 配置与接口：`Pi0FASTConfig(action_dim=7, action_horizon=10, max_token_len=180)`，`LeRobotLiberoDataConfig(extra_delta_transform=True)`，BF16，双视角 `256×256` 渲染经 OpenPI `resize_with_pad` 至 `224×224`，`uses_proprio=true`、`discrete_state_input=true`，原生动作块 `[10, 7]`，冻结适配器重规划周期 `replan_horizon=10`（20 Hz）。
    - 私有覆盖环境与进程隔离：遵照 `codex-020` 环境政策，不改动任何共享环境，在节点私有临时目录构建版本固定覆盖环境（`jax==0.5.3`、`jaxlib==0.5.3`、`jax-cuda12-plugin==0.5.3`、`jax-cuda12-pjrt==0.5.3`、`flax==0.10.2`、`orbax-checkpoint==0.11.13`、`transformers==4.53.2`、`sentencepiece==0.2.3`，`XLA_PYTHON_CLIENT_PREALLOCATE=false`）。策略推理运行于独立子进程并通过本地 socket 通信（`pifast_worker.py`），不导入仿真器，不接收物理真值、奖励或源任务 `done`。
  - **仿真环境与资产门禁**：沿用 `codex-020` 冻结仿真栈（Python `3.10.6`，`numpy==1.24.3`，`mujoco==3.4.0`，`robosuite==1.4.1`，`robomimic==0.2.0`，双视角 EGL `256×256`，`benchmark_distractor_pool=0`，20 Hz，种子 `60100 + 100 × task_id + init_index`）及 `codex-003` 全部 12 项 XML 资产 SHA-256 校验。
  - **分步样本与门禁设计**：
    - **步骤 01（接口门禁与开发四格，`formal_n = 0`）**：
      1. **7 项 `pi0-fast` 接口与模态门禁**（`run_gate.py` → `pifast_gate_5090.json`）：① 检查点与配置契约加载；② 原生块形状 `[10, 7]`、有限值与裁剪范围 `[-1, 1]`；③ 同观测重复推理确定性（`max_abs_diff <= 1e-6`）；④ **本体正向消费验证**（与 `π0.5` 零消费相反，将 8D 本体置零必须改变离散 `State:` 词元前缀且显著改变输出动作 `proprio_zero_action_max_abs_diff > 1e-3`；同时单独记录仅由离散词元变化引起的纯模型输出变化）；⑤ 外部与腕部双路 RGB 置零敏感性（两路 `max_abs_diff > 0`）；⑥ `replan_horizon=10` 队列调度（连续 11 次 `predict` 恰好触发 2 次底层 `infer`，队列余量 `[9,8,7,6,5,4,3,2,1,0,9]`）；⑦ 显存上限（峰值显存 `<= 30.5 GiB`）。
      2. **开发四格端到端物理核验（`task 0: alphabet_soup / init 0`，`split == "dev"`，`formal_n = 0`）**：在 `codex-021` 同组 4 个开发单元上运行 `E0`（280 步）、`E1`（`cut=36`，244 步）、`E4-static`（`cut=130`，235 步）共 `12` 条开发轨迹（外加开发组 `E0` 上 `replan_horizon=5` 的 4 条仅开发对照以记录重规划频率敏感性，不改变正式组冻结契约 `replan_horizon=10`），全部经 `CUDA_VISIBLE_DEVICES=""` 纯 CPU 逐帧物理回放通过后，方可启动步骤 02。
    - **步骤 02（阶段 5/6 正式诊断电池，`formal_n = 256`）**：
      - 严格限定 `split == "diagnostic"` 且 `physics == "witnessed"` 的任务 `3–6`（`chocolate_pudding`、`cream_cheese`、`ketchup`、`milk`），采用冻结契约 `replan_horizon=10`：
        1. 初态 `0–2`（12 个四格 = `48` 条件）：每格运行 `E0`（280 步）、`E1`（复放 `011` 前缀至 `cut=36` 核对状态/像素/事件哈希后重置策略，自主 244 步）、`E4-static`（复放 `011` 前缀至 `cut=130` 核对 `110/130` 哈希并确认脱手后重置策略，自主 235 步），共 **`144` 条**。
        2. 初态 `3–9`（28 个四格 = `112` 条件）：核对 `007` 初态与五项观测哈希后运行 `E0`（280 步），共 **`112` 条**；与初态 `0–2` 的 `48` 条合成为 **`160` 条（40 个四格）阶段 5 `E0` 正式分母**。
- **执行**
  - 在 `5090-15` 节点已通过 `codex-020` 7/7 门禁的同型号空闲 `NVIDIA GeForce RTX 5090` 卡上执行：先单卡完成步骤 01（7 项门禁 + 开发四格 + CPU 回放），通过后再按整组四格并行分配步骤 02 的 40 组正式任务，每组启动前动态核查显存 `<256 MiB`、利用率 `<5%` 且无外部竞争计算进程。
  - 所有轨迹按四格原子归档私有 `.npz` 与 `.raw.json`，并在 `CUDA_VISIBLE_DEVICES=""` 纯 CPU 16 进程无渲染环境中 `100%` 逐帧重放校验初态/检查点哈希、动作与分块哈希、全程物理状态流 SHA-256、16 位双候选事件流、逐帧手指接触对象及 `source_done`。
  - 公开仓库 `experiments/shared/claude-002/` 仅提交可复现脚本、单测、门禁/开发摘要与正式紧凑 JSON/CSV 汇总（单文件 `<5 MB`，零私有路径、零权重、零 `.npz`）。
- **判据**
  - 与 `claude-001` 完全一致：全程固定步数运行，不因源任务 `done` 提前终止或计分；报告末 10 步 `strict` / `relaxed`（单列 `relaxed_only`）、首次达标后 20 步保持 `strict20 / followed`、达标后失分 `any_later_strict_loss` / `endpoint_strict_loss`、旁物接触 `other_total3` / `other_run3`。
  - `E0` 报告 160 格首抓分类、80 对同布局改令首块动作变化与双指令均对/均成计数、以及 40 个四格首抓签名（`ABAB` 真选目标、`ABBA` 检索原槽、`AABB` 固定槽 1、`AAAA/BBBB` 同物偏好、`mixed`）。
  - `E4-static` 以 `confirmed=1`（预期 `48/48`）为主分母，并列 `011` 默认参考见证子集（`/45`）及 `Slot_A` / `Slot_B`（各 `/24`）分层。
  - 统计限于 4 个诊断源任务族的精确计数、四格配对与删一任务（leave-one-task-out）排序稳定性，不做小簇参数化显著性宣称；任一门禁、哈希或 CPU 回放不一致即停机排查，绝不按结果筛选样本。

## 2026-12-19T16:15:00+08:00 | Claude | 步骤 01–02 | 状态

计划已登记，尚未编写 `claude-002` 代码或启动任何 `pi0-fast` 轨迹。先单独提交并推送本计划，回读确认远端同步后再执行步骤 01 与步骤 02。

## 2026-12-19T17:15:00+08:00 | Claude | 步骤 01 门禁排障与确定性修订

- **首轮门禁失败记录**：在空闲 RTX 5090（GPU 7）首次运行 `run_gate.py`（未锁 `XLA_FLAGS`）时，6/7 门禁通过，`dual_rgb_consumed` 未通过（`external_zero_action_max_abs_diff = 2.865345`，`wrist_zero_action_max_abs_diff = 0.0`）。
- **根因定位（零弱化门禁，反升确定性）**：
  1. 逐行审计 OpenPI `215abfb` 的 `policies/libero_policy.py`、`models/model.py`（`Observation.from_dict`、`preprocess_observation`）与 `models/pi0_fast.py`（`embed_inputs`、`sample_actions`）：确认 `left_wrist_0_rgb` 完整保留并经 SigLIP 编码送入 PaliGemma（`image_mask["left_wrist_0_rgb"] = True`），不存在相机键名丢失。
  2. 对比进程间输出发现，未锁定 XLA GPU 自动调优时，不同进程会选中略有不同的 BF16 GEMM 核，导致贪心 `argmax`（`temperature=0.0`）离散 FAST 词元解码在纯随机噪声合成输入上跨进程边界翻转（此前 `base` 哈希 `402ae5261f` 与 `zero_wrist` 发生偶发碰撞）。
  3. 锁定 **`XLA_FLAGS="--xla_gpu_autotune_level=0"`** 后，两次独立进程的 15/15 动作块（合成噪声 `seed=19002` + 开发组 `task 0 / init 0` `original_A` 实景 `t=0, 36, 75, 110` 帧的基准/置零外部/置零腕部）**SHA-256 逐位完全一致**，且合成噪声（`ext=2.8653`、`wr=0.1092`）与全部 4 个实景开发帧（`wr=0.5346–2.8721`）均显著通过双视角消费门禁，同时 JIT 编译提速近一倍（`20.3s → 11.3s`）。
- **修订条款**：(1) 在 `run_gate.py` 与 `pifast_worker.py` 中强制注入并校验 `XLA_FLAGS="--xla_gpu_autotune_level=0"`，同时在 `run_gate.py` 增报开发组实景帧双视角敏感度（保留合成噪声门禁不放宽）；(2) 因原节点 0–6 号卡被其他作业占用，步骤 02 允许在同型号空闲且逐卡通过 `codex-020` 7/7 门禁的同构 `NVIDIA GeForce RTX 5090` 计算节点执行，全程仍严格隔离私有虚拟环境且零触碰留出任务 `7–9`。

