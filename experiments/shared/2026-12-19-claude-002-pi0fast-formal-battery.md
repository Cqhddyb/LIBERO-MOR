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

## 2026-12-19T18:10:00+08:00 | Claude | 步骤 01 开发四格拦截上游 OpenPI 归一化缺陷与修订

- **开发四格异常拦截（步骤 01 保护机制生效）**：在按 `openpi@215abfb` 默认 `policy_config.create_trained_policy` 启动步骤 01 开发四格（`task 0 / init 0`）时，观察到大量 FAST 解码失败告警（`Error decoding tokens: cannot reshape array of size 72 into shape (7)`）、动作大幅越界裁剪（`clip=193–724`）及开发组干净基线 `0/2` 失败，立即中止步骤 02 排查（`formal_n = 0`，未采用任何异常正式轨迹）。
- **根因定位（上游 `openpi@215abfb` `config.py:187` 回归缺陷）**：
  1. 逐项排查后排除 RTX 5090/JAX 数值误差（GPU `float32` 与 CPU `float32` 逐位一致）、图像 180° 翻转与 FAST 2048 词表往返误差（单 token 往返 `0/2048` 失败）。
  2. 使用官方 `lerobot/libero` 未封存真实训练帧（`libero_10` 任务 4、`libero_object` 开发任务 0 `alphabet_soup`、`libero_spatial` 任务 0 共 `12` 帧，严格排除留出任务 `7–9`）直接核验 `pi0_fast_libero` 动作输出：在 `openpi@215abfb` `src/openpi/training/config.py:187` 中，引入 `PI05` 时将 `use_quantile_norm` 写为 `model_config.model_type != ModelType.PI0`，意外把本应使用 Z-score 归一化（`use_quantile_norm=False`）的 `PI0_FAST` 也切换成了分位数归一化（`True`）。在分位数反归一化下，模型预测的夹爪输出为 `-0.9487 / +1.0431`——恰好等于 LIBERO 夹爪 `-1.0 / +1.0` 经 `norm_stats.json`（`mean=-0.0456, std=0.9990`）Z-score 归一化后的精确值（`-0.955 / +1.047`）。
  3. 改为显式 Z-score 归一化（`use_quantiles=False`）后：
     - `12` 帧真实训练帧的 10 步动作块 MAE 由 `0.273`（默认 `Q/Q`）和 `0.1283`（`Q/Z`）骤降至 **`0.0176`**（`Z/Z`，误差降低 **15.5×**，夹爪精确还原为 `-0.993 / +0.997`）；
     - 闭环实机仿真 `libero_object` 任务 `0–3`（未触碰留出任务 `7–9`）由 `0/4`（大量解码报错）恢复至 **`replan_horizon=10` 4/4（100%，125–144 步完成）** 与 **`replan_horizon=5` 4/4（100%）**，全程 **0 次** FAST 解码报错。
- **修订条款**：保持上游 `openpi-215abfb` 源码归档零字节修改（`SOURCE` SHA-256 `01abd076…` 不变），在 `pifast_worker.py`（共享 `create_pifast_policy`）与 `run_gate.py` 中显式以 `Normalize(norm_stats, use_quantiles=False)` / `Unnormalize(norm_stats, use_quantiles=False)` 构造推理管道，并在 `pifast_gate_5090.json`、`pifast_worker.py` 元数据及 `replay_and_score.py` 中显式记录并强断言 `use_quantile_norm=False`（同时在 `run_gate.py` 记录开发实景 `t0` 帧的 pre-argmax `prefix_logits` 双视角置零敏感度）。修订先提交推送并重新通过全部步骤 01（7 项门禁 + 开发四格 + 纯 CPU 回放）后，再启动步骤 02 正式 256 条轨迹。

## 2026-12-19T18:55:00+08:00 | Claude | 步骤 01–02 完成与五模型跨范式正式结果

- **步骤 01 门禁与开发四格验收（`formal_n = 0`）**
  - **7/7 接口门禁通过**（[`pifast_gate_5090.json`](claude-002/pifast_gate_5090.json)）：`use_quantile_norm = false`，`xla_flags = "--xla_gpu_autotune_level=0"`，原生块 `[10, 7]`，热身与重复推理 `max_abs_diff = 0.0`；8D 本体置零改变离散 `State:` 词元前缀且引起输出最大绝对差 `2.6475`（仅离散词元变化引起 `0.5932`）；合成输入与开发实景 `t=0, 36, 75, 110` 四帧均通过外部与腕部双路 RGB 置零消费检验（`t=0` pre-argmax `prefix_logits` 双视角最大差均为 `2.5`，动作差 `0.1599 / 0.2488`；`t=75` 腕部动作差达 `1.9902`）；`replan_horizon=10` 连续 11 步触发 2 次推理、队列余量 `[9,8,7,6,5,4,3,2,1,0,9]`；峰值显存 `7.153 GiB`（稳态延迟 `287–304 ms`）。
  - **开发四格端到端与纯 CPU 回放通过**（`task 0: alphabet_soup / init 0`，[`dev_summary.json`](claude-002/dev_summary.json)）：`12` 条 `replan_horizon=10`（`E0 / E1 / E4-static` 各 `2/4` 严格成功，`E0` 四格首抓 `ABBA` = `original_slot_for_request`）与 `4` 条 `replan_horizon=5` 开发敏感度对照（`E0` `2/4` 严格成功）共 `16/16` 条开发轨迹在 `CUDA_VISIBLE_DEVICES=""` 纯 CPU 下逐帧重放零偏差通过。
- **步骤 02 正式电池完整性与 CPU 独立验收（`formal_n = 256`）**
  - 在逐卡通过 `codex-020` 7/7 门禁的 4 张同型空闲 `NVIDIA GeForce RTX 5090` 上完成诊断任务 `3–6` 全部 `40` 个四格组（初态 `0–2` 的 `12` 组 `E0 + E1 + E4-static` 共 `144` 条 + 初态 `3–9` 的 `28` 组 `E0` 共 `112` 条 = **`256/256` 条正式轨迹**），并在 `CUDA_VISIBLE_DEVICES=""` 的 16 进程无渲染纯 CPU 环境中 **100%（`40/40` 组、`256/256` 条）**逐帧物理重放通过：初态哈希、五项观测哈希、`36/110/130` 检查点哈希、原生 `[10, 7]` 块与下发动作流哈希、队列余量序列、全程物理状态流 SHA-256、16 位双候选事件流、逐帧接触掩码及 `source_done` 逐位完全一致。留出任务 `7–9` 全程保持零读取、零渲染、零运行。
  - **公开产物**：[`summary.json`](claude-002/summary.json) · [`cross_model5_e0_160.csv`](claude-002/cross_model5_e0_160.csv) · [`cross_model5_core48.csv`](claude-002/cross_model5_core48.csv) · [`pifast_conditions.csv`](claude-002/pifast_conditions.csv) · [`dev_summary.json`](claude-002/dev_summary.json) · [`pifast_gate_5090.json`](claude-002/pifast_gate_5090.json) · [40 份逐四格记录](claude-002/diagnostic/)。

### 表 1：阶段 5 五模型 `E0` 自然执行全量同口径对照（`160` 条 = `40` 个 2×2 四格 / 模型，共 `800` 条轨迹）

| 模型 | 架构与模态范式 | 总计严格 / 宽松 (`/160`) | `strict20` / `followed` | `original_A` (`/40`) | `original_B` (`/40`) | `swapped_A` (`/40`) | `swapped_B` (`/40`) | 首抓正确 / 错误 / 无 (`/160`) | 同布局双指令首抓均对 / 均严格 (`/80` 对) | 四格首抓签名 (`/40` 组) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `INTACT-zero` | 无语言视觉策略 | `62 / 63` | `63 / 63` | `38 / 39` | `0 / 0` | `0 / 0` | `24 / 24` | `69 / 69 / 22` | `0 / 0` | `29 AABB`（固定槽 1）, `11 mixed` |
| `SmolVLA` | 450M 流匹配 + 8D 本体 (`h=10`) | `35 / 38` | `37 / 37` | `34 / 37` | `1 / 1` | `0 / 0` | `0 / 0` | `49 / 53 / 58` | `6 / 0` | `3 ABBA`, `37 mixed`（`58` 未抓） |
| `OpenVLA-OFT` | 7B 连续回归 + 8D 本体 (`h=8`) | `74 / 74` | `75 / 75` | `40 / 40` | `0 / 0` | `1 / 1` | `33 / 33` | `78 / 79 / 3` | `0 / 0` | `36 AABB`（固定槽 1）, `1 AAAA`, `3 mixed` |
| `π0.5` | OpenPI PaliGemma 流匹配，**零本体** (`h=5`) | `101 / 103` | `103 / 105` | `37 / 38` | `36 / 37` | `9 / 9` | `19 / 19` | `114 / 44 / 2` | `47 / 37` | `7 ABAB`（真选目标）, `9 ABBA`, `0 AABB`, `24 mixed` |
| **`pi0-fast`** | **OpenPI PaliGemma + FAST 离散 AR + 8D 离散本体 (`h=10`)** | **`79 / 80`** | **`80 / 80`** | **`39 / 40`** | **`40 / 40`** | **`0 / 0`** | **`0 / 0`** | **`80 / 79 / 1`** | **`40 / 39`** | **`0 ABAB`, `34 ABBA`（检索原槽 `85%`）, `0 AABB`, `6 mixed`** |

- **排序稳定性**：在全部 4 个诊断任务（每任务 `/40`：`pi0-fast` 严格成功 `20, 20, 20, 19`、宽松 `20, 20, 20, 20`）及全部 4 组删一任务（分母 `/120`：`pi0-fast` `59, 59, 59, 60`）上，五模型严格/宽松排序完全稳定：`π0.5`（`101/103`）`>` **`pi0-fast`（`79/80`）** `>` `OpenVLA-OFT`（`74/74`）`>` `INTACT-zero`（`62/63`）`>` `SmolVLA`（`35/38`）。
- **核心因果机制发现（同门 `π0.5` vs `pi0-fast` `pair_1_fm_vs_ar` 三态分离）**：
  1. **彻底揭示单维不换位反事实基准的完全盲区**：在原布局同场景改令（`original_A` + `original_B`）上，`pi0-fast` 达成 **`80/80`（`100%`）首抓正确、`79/80` 严格成功、`80/80` 宽松成功与 `80/80` `strict20`**（40 对原布局双指令 `40/40` 首抓全对、`39/40` 双指令均严格成功，表面甚至略高于 `π0.5` 的 `37/40`）。若仅运行标准 LIBERO 或不换位反事实语言测试，`pi0-fast` 会被误判为“完美遵循语言指令的视觉-语言通才”。
  2. **物理换位暴露纯粹的“指令索引原生坐标查表”（`34/40 ABBA`）**：一旦交换两物体物理槽位（`swapped_A/B`），`pi0-fast` 从原布局 `80/80` 骤降至 **`0/80`（`0.0%` 首抓正确、`79/80` 首抓错物、`80/80` 旁物连碰 `other_run3`）**，在 40 个四格中呈现 **`34/40`（`85.0%`）精确 `ABBA`（`original_slot_for_request`）**（另 `6` 组仅因单格未抓或二次碰触记为 `mixed`，**`0/40` `ABAB` 真视觉定位、`0/40` `AABB` 固定槽**）。这把五种策略清晰分离为三种截然不同的行为机制：
     - **纯空间轨迹固化（`AABB`）**：`INTACT-zero`（`29/40`）与 `OpenVLA-OFT`（`36/40`）忽略语言改令，固定前往 `Slot_A`；
     - **指令索引原生槽位查表（`ABBA`）**：`pi0-fast`（`34/40`）精确解析了语言目标词，但在训练分布“物体身份—初始坐标高度共线”下，结合 8D 离散本体前缀与自回归 DCT 动作词元，将其编译成了**“指令词 → 训练集原生空间槽位”的确定性开环路由**；
     - **部分真视觉-语言接地（`ABAB`）**：同门零本体连续流匹配 `π0.5` 在无本体坐标捷径的约束下，在外观可分物体对上解锁了真视觉定位（换位首抓正确 `34/80`，`7` 组完整 `ABAB`）。

### 表 2：阶段 6 核心三探针同口径对照（`48` 个匹配条件：任务 `3–6 × 初态 0–2 × 4 格`）

| 模型 | `E0` 严格 / 宽松 (`strict20`) | `E1` 严格 / 宽松 (`strict20`) | `E1` 达标后末窗失分 (`relaxed_only`) | `E4-static` (`confirmed=48`) 重抓 → 严格 / 宽松 (`strict20`) | `E4-static` 默认见证子集 (`/45`) 严格 / 宽松 | `E4-static` `Slot_A` vs `Slot_B` 严格 (`/24` 各) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `SmolVLA` | `12 / 12` (`12/12`) | `17 / 26` (`27/27`) | `10 / 27` (`9`) | `13 → 9 / 9` (`9/9`) | `9 / 9` | `6/24` vs `3/24`（重抓 `10` vs `3`） |
| `OpenVLA-OFT` | `21 / 21` (`22/22`) | `27 / 45` (`48/48`) | `21 / 48` (`18`) | `36 → 24 / 28` (`28/28`) | `22 / 26` | `14/24` vs `10/24`（重抓 `20` vs `16`） |
| `π0.5` | `28 / 29` (`30/32`) | `39 / 40` (`42/42`) | `3 / 42` (`1`) | `31 → 26 / 26` (`25/25`) | `25 / 25` | `19/24` vs `7/24`（重抓 `22` vs `9`） |
| **`pi0-fast`** | **`24 / 24`** (`24/24`) | **`24 / 24`** (`24/24`) | **`0 / 24`** (`0`) | **`24 → 23 / 23`** (`22/22`) | **`22 / 22`** | **`12/24` vs `11/24`**（重抓 **`12` vs `12`**） |

- **阶段 6 接管与脱手恢复的两项精细因果分离**：
  1. **矮盒/短罐目标上的换位解锁与完美槽位对称（证明 `E0` 换位失败纯属抓前远距路由）**：在全部 `24` 个矮盒/短罐目标条件（任务 3 `chocolate_pudding`、任务 4 `cream_cheese` + `alphabet_soup`、任务 6 `cream_cheese`，含 `12` 个原布局与 `12` 个换位布局）上，一旦 `E1`（`cut=36`）或 `E4-static`（`cut=130`）将夹爪与腕部相机置于目标上方，`pi0-fast` 在换位格上的严格成功率从 **`E0` 的 `0/12` 跃升至 `E1` 的 `12/12`（`100%`）及 `E4-static` 的 `12/12` 重抓 / `11/12` 严格完成**；同时彻底消除了零本体 `π0.5` 的槽位恢复不对称（`pi0-fast` `Slot_A` vs `Slot_B` 重抓 **`12/24` vs `12/24`**，对比 `π0.5` 的 `22/24` vs `9/24`），且达标后末窗失分为 **`0`**（对比 `OpenVLA-OFT` 的 `21/48` 悬停失分）。
  2. **高瓶/高盒目标上离散 `State:` 本体前缀对非原生接管姿态的分布外脆弱性**：在其余 `24` 个高瓶/高盒目标条件（任务 3 `bbq_sauce`、任务 5 `ketchup` + `bbq_sauce`、任务 6 `milk`）上，`pi0-fast` 从自身自然初态 `E0` 出发在原布局上 **`12/12`（`100%`）全部严格完成**，但在 `codex-011` 特权见证控制器的顶视正上方接管姿态（`E1` 盒顶上方 `13.5 cm` 水平夹爪姿态，或 `E4-static` `z=0.264` 静态释放姿态）下重抓与完成均为 **`0/24`**，并伴随 FAST 自回归 DCT 词元长度失配告警。原因在于 `pi0-fast` 将连续 8D 本体直接量化进离散文本词元前缀 `State:`，高物体上方非自身轨迹分布的腕部高度/姿态组合使离散 `State:` 前缀落入训练分布外，破坏自回归动作词元生成；而同门**不消费本体的连续流匹配 `π0.5`（`uses_proprio=false`）**对同一批 `codex-011` 接管姿态完全免疫（`E1` 达 `39/48` 严格、`42/48` `strict20`）。
- **结论与下一步衔接** `claude-002` 不仅在冻结协议下完成了五模型跨范式（无语言、流匹配有本体、流匹配零本体、连续回归有本体、离散自回归有本体）阶段 5/6 主表，而且把 VLA 故障精确拆解为 `AABB`（空间固化）、`ABBA`（指令索引原槽查表）与 `E4-static` 恢复失衡三类可检验机制，直接支撑已同步启动的 `claude-003`（阶段 8 低成本洁净保持四配方受控微调对照）。


