# Codex-023: Parallel P0-10 Closure and 5090-14 Model-Gate Preflight

**时间**：2026-12-23（UTC+8）  
**作者**：Codex  
**基线**：`v2-dev` at `fd1921b`   
**目的**：在 `5090-13` 维修期间，推进不依赖该节点的 P0 收尾，并核对 `5090-14` 是否具备新增模型 Gate 0.3 的真实运行条件。

## 不变约束

- 不读取、渲染、训练或评估 `libero_object` 保留任务 7--9。
- 不修改冻结 Manifest、分母、物理协议、计分规则或已封存 Stage 8 结果。
- Stage 8B 只能使用原始 Stage 8 mmap/cache 和同源 on-manifold pools；缺失时保持阻塞。
- Stage 9 需要用户、Codex、Gemini 三方明确批准，本记录不授权启动。
- 不把 I/O 契约测试、bridge contract 或静态兼容性报告写成真实模型成绩或 RUA 能力结果。

## 并行工作分组

### A. 5090-14：MolmoAct2 / RoVLA Gate 0.3

先检查 checkpoint、上游 runtime、当前仓库 checkout、适配器和依赖。只有以下条件全部通过才允许单卡 Gate 0.3：

1. checkpoint provenance、commit/tag、配置和 manifest hash 可记录；
2. worker 能在独立进程启动，且不导入 MuJoCo；
3. 两路 RGB、本体状态和动作范围契约通过；
4. reset determinism、模态消费审计和纯 CPU replay 入口可用。

Gate 通过后再分配共同 Core-560；在此之前不占用 8 卡做完整评测。

### B. RUA 运行前准备

复核 `codex-022` bridge 的正式 runner 所需私有 `codex-021` quartet、simulator stack、权限边界和双轨 Pace 日志。仅保留 contract smoke；没有真实 agent 和完整审计日志时不启动正式 RUA evaluation。

### C. CPU/P0-10 收尾

- 从已提交 Table 1 自动生成 Figure 4，并将来源纳入论文与匿名复现包；
- 保留内部 `pace_drop_pp = Lockstep - Pace`，将论文展示字段明确为 `Delta Pace = Pace - Lockstep`；
- 运行 claim audit、RUA bridge tests、Pace tests 和匿名包构建，确保所有数字仍可独立复算；
- 不用旧大纲数字填补 Figure 1，也不对 Stage 8B/9 做正向表述。

## 2026-12-23 预检结果

- 本地 claim audit：`21/21 PASS`。
- RUA bridge contract：`4/4 PASS`，`formal_n=0`，不构成能力结果。
- Pace engine tests：`3/3 PASS`。
- `5090-14`：8 张 RTX 5090 在线且近似空闲；节点可 SSH 进入。
- `5090-14` 当前可见目录没有 MolmoAct2 或 RoVLA checkpoint/runtime，也没有当前 `v2-dev` 的完整 Git checkout；仅发现旧的部分仓库目录和 pi0.5 资产。因此 A 组暂不能启动真实 Gate 0.3。
- Stage 8B 同源输入仍未发现，继续保持 `blocked_same_provenance_inputs`。

## 下一步解锁条件

1. 用户或 Gemini 提供/确认 MolmoAct2、RoVLA 的 checkpoint、runtime 和适配器位置后，先做单卡 Gate 0.3；
2. `5090-13` 修复后优先恢复同源 Stage 8 mmap/cache 与两个 on-manifold pool，再重跑 preflight；
3. 新增模型只有在 Gate 0.3、CPU replay、provenance 和封存隔离都通过后才进入主表；
4. 任何 Stage 9 处方和盲测范围另行三方批准。

**状态**：`A blocked_on_assets; B blocked_on_private_runner; C ready_to_execute`

## 2026-12-23T11:40:00+08:00 | Codex | 实际远端尝试结果

- `5090-14` 已确认在线，8 张 RTX 5090 空闲，数据盘仍有约 2.2 TB 可用空间。
- MolmoAct2-LIBERO 的公开模型元数据已核对，Hub commit 为 `0d24a92bd1faf321ef497c3bbd5681af97c65aa2`，包含 5 个 safetensors 分片和 LIBERO `norm_stats.json`。下载任务已在远端后台启动；小文件已落盘，大分片受到 Hugging Face egress 限速，当前只能以几十 KB/s 级别推进，未把未完成下载当作 checkpoint 可用。
- RoVLA 官方仓库已拉取到当前 `main` 的 commit `dfa62b55980b052cedf4891f330194f37593b315`。仓库公开内容提供训练脚本和基座模型路径，没有可直接下载的 RoVLA LIBERO fine-tuned checkpoint；因此不把 GR00T 基座冒充 RoVLA 权重。
- `codex-022` bridge contract 在 `5090-14` 的最小 Python 环境中 `4/4 PASS`。
- 真实 `run22.py` 已尝试启动。依次补齐了公开的 `codex-010/007/006/004/003` 代码路径后，当前阻塞点是远端仿真栈尚未完成安装（`mujoco`）。仿真依赖安装已转为后台任务；即使依赖安装完成，仍需同源 `phase21` quartet、gate JSON 和 simulator provenance 才能进入正式 RUA physical audit。
- 本次未读取、渲染、训练或评估 `libero_object` 任务 7--9，也未修改 Stage 8B/9 输入或结果。

**更新状态**：`A downloading_throttled; B bridge_passed_physical_runner_blocked_on_sim_and_phase21; C complete`

