# Codex-024 · B2 真实 RUA 与 B3 模型扩展并行预检

## 2026-12-23T14:30:00+08:00 | Codex | 步骤 01 | 计划

- **同步与冲突检查** 以本地 `v2-dev@9bb7614` 为可核验基线；当前 GitHub 连接失败，Gemini 报告中的 `e185f8a` 尚未在本工作区独立复核。相关记录为 `EXPERIMENT_PLAN.md`、`2026-12-23-codex-023-rua-preflight.md`、`2026-12-22-vla-diag-multimodel-and-pace.md` 与 `codex-022/README.md`。不改写冻结 Manifest、历史 Stage 8 结果、主表既有分母或任务 7--9。
- **目的** 并行推进 P1-2（首个真实 RUA）与 P1-4（扩至 10--12 个模型）的可执行部分。B2 只有在同源 `phase21` quartet、OpenPI runtime/checkpoint、仿真 provenance 和双轨审计全部到位后才允许正式计分；B3 只有在新模型 checkpoint、Gate 0.3、纯 CPU replay 和 sealed-task isolation 全部通过后才允许进入新增模型表。
- **设置**
  - B2：`codex-022/run22.py` 与 `bridge_v2.py`，独立预检目录；当前 `formal_n=0`。查找不到私有 quartet 时只记录阻塞，不用公开替代数据绕门禁。
  - B3：优先 `molmoact2_libero`；按 `artifacts/model_io_contracts.json` 的契约和固定 `manifest_vla_diag_core_v1.json`，新增模型使用独立 `codex-024-b3-molmoact2/` 输出，不回填旧 8 模型结果。RoVLA 无可验证 LIBERO 微调权重时保持 `not eligible`。
  - 资源：5090-12 使用 GPU 0--7；H20-96-2 使用 GPU 0--3。两条实验不共享输出目录，不在同一 GPU 上叠加进程。
- **执行**
  1. 在 5090-12 与 H20-96-2 只读检查私有 RUA quartet、仿真环境、checkpoint 与磁盘。
  2. 可恢复下载 MolmoAct2 到独立目录，完成文件大小/SHA-256 后再做单卡 Gate 0.3。
  3. B2 只运行环境/bridge preflight；私有输入出现后再按原始四格双轨 runner 启动。
  4. 任何新增模型正式评测前先追加结果记录并单独提交；不得把 Gate 0.3 或 bridge contract 写成能力成绩。
- **判据**
  - B2：私有 quartet、runtime、checkpoint、simulator hash、sealed isolation、双轨日志齐全；缺一项则 `blocked_same_provenance_inputs`，不产生正式分母。
  - B3：checkpoint 完整且 provenance 可复核；Gate 0.3 PASS；适用轨迹全部纯 CPU replay PASS；任务 7--9 零读取/零渲染/零提示词/零训练/零评测。否则只保留 preflight 结果。

## 2026-12-23T14:30:00+08:00 | Codex → 用户 / Gemini | 执行边界

B2 与 B3 可以并行，但当前仅 B3 的 MolmoAct2 资产准备具备公开可执行路径；B2 仍需原始私有资产。RoVLA 不以 GR00T 基座替代。该记录不授权 Stage 9，也不改变 `EXPERIMENT_PLAN.md` 的 P0/P1 范围。

## 2026-12-24T16:50:11+08:00 | Codex | 步骤 02 | 迁移、权重与接口预检计划

- **同步/授权** 已同步 `origin/v2-dev@c1b300f`，`e185f8a` 已在历史内。以用户新授权替代步骤 01 的资源清单：仅在授权的 4090、5090（含 D）、Pro 6000D 上使用空卡；H 系列需事先单独获批，本轮不用。跳过维修节点，不中止/挤占其他任务。结果按设备分开，不跨设备合并 Pace。
- **B2 私有前置** 优先核验已归档完整 021 四格；否则从同源 reference、011 oracle、仿真包、OpenPI `215abfb`、π0.5 权重、归一化与 tokenizer 恢复。5090 上可补 `original_A`，仅当所有模型签名和环境门禁一致时复用另外三格；换卡型则先复验对应 018、020、prefix-check，在同类卡上重建全部四格。CPU control 和逐帧 replay、022 bridge 分目录存证；不论结果均 `formal_n=0`。不打包留出任务，仿真输入按开发任务白名单取用。
- **B2 真实工具代理预检** 独立 `codex-024-rua/`，采用本地 `Qwen/Qwen3-VL-2B-Instruct@89644892e4d85e24eaac8bacfd4f463576704203` BF16 贪心生成受限工具调用，非外部付费 API，不宣称是 PEAR。仅自然语言、双视图、本体和中性预算/工具反馈；不得读取任务标识、特权状态或调用外部程序，不使用录像或原生策略代生成。先测试协议、离线权重和开发态闭环，记录拒绝、停止、工具步骤和延迟；正式阶段另登提示/预算和固定 39 对 Lockstep / 20 Hz Pace，逐条独立 CPU 验真。
- **B3** 独立 `codex-024-b3-{molmoact2,tbdvla}/`。MolmoAct2-LIBERO 固定 `0d24a92bd1faf321ef497c3bbd5681af97c65aa2`、continuous、10 步去噪、原生 10/10（8 只属另轨）；补入现有契约 `sean1295/tbdvla_libero@399fc49ccc3450ea2056800e585b970856b3facb`，核对官方 LeRobot 实现和 16/16 契约，若不符则先记录差异再决定。RoVLA 不用基座替代。允许并行下载/断点续传、独立环境准备、单卡 Gate 0.3 和开发检查；逐文件核官方 revision 的 LFS SHA-256 / Git blob、检查原生 shape、方向、夹爪、重置确定性、模态响应、IPC 隔离，异常只记预检失败。正式核心及 Pace 仍按步骤 01 先登记再运行。
- **边界** 严格沿用冻结分母；`libero_object` 7–9 继续封存；不启动 Stage 8B/9，不改三方总览或已有表格。只公布代码、校验摘要与不含私有内容的日志。

## 2026-12-24T17:05:02+08:00 | Codex | 步骤 02 预检结果与步骤 03 开发协议

- **依据 `dadf515`** 两个 2B checkpoint 已按固定 revision 全量核对运行文件（Qwen 模型 SHA-256 `7de1838c87a5349b016c26a1c3f7d2bc400a3d485f95ef39a7059ffd734977a0`；TBD `331255312f5fac0f7c962f927b08e1fbb36fe5fec52265a8351a51e6a82ab4dd`）。Molmo 前两片与 tokenizer 对上固定版本，第三片在原节点停滞，已停止本次下载器并迁移续传；不以残片执行自定义代码。4090 迁移旧四格时先后缺依赖文件和 `gate.log`，修复后 020 通过但 011 的初态哈希不符（双图一致，本体不一致，最大状态差 `1.395e-15`），原仿真包复试仍失败，放弃这台机器上的 021，不放宽判据；换回同类 5090 四格 prefix-check 全过。该现象不证明 GPU 因果，不替换四族清单的独立门禁。
- **TBD 执行差异** 冻结契约写 16/16；实际 `config.json` 为 `chunk_size=16, n_action_steps=12, n_diffusion_steps=2, latency_timestep=0, max_task_tokens=64`。官方 `TBD-VLA/lerobot@41c746ed487520cf6cc49eb767d090837691e2b2` 的 `predict_action_chunk` 只返回 12 步。故独立扩展用原生 16/12、SDPA、BF16、关编译，逐条查任务词数，官方双图 180° + 8D state、保存的预/后处理和严格全量加载；不补 4 步、不改总契约。Molmo 同样依官方 `allenai/molmoact2@6070080a20321b4f498ab30f28e1d09ac465edb7` 的 `LiberoProcessorStep` 双图转 180°，4090 BF16，无图捕获。两者均只在重置零差、两路视觉/语言/本体扰动有响应、形状及权限检查通过后进入下一步。
- **工具代理开发协议** `Qwen3-VL-2B-Instruct` 本地 BF16，贪心、最多 32 新 token、双图转 180°，仅提示当前目标、观测、剩余预算和前次命令/执行/状态。仅允许 `MOVE dx dy dz yaw grip`（整厘米各 ±15，世界 Z 轴整数角 ±45°，OPEN/CLOSE）和 `STOP`，动作转换为相对当前观测锚定的绝对位姿，复用 022 四元数和每步反馈控制，20 步/请求，末段按预算裁剪。拒绝无工具步，独立记 20 步保护保持；STOP 不是成功，余下计时保持。按原 20 Hz 的 `ceil(min(ms,2500)/50)-1` 非负等待，保夹爪，原始时延不截断。单独计拒绝、实际控制、等待及停止保持，记录私有输入/请求摘要、延迟和逐步动作；不执行模型代码。正式前仅做非计分 smoke：同一非封存 `s0` 开发初态、双轨全预算、CPU 复核，必需真实有效的运动工具调用；不将开发轨迹复用到正式样本。固定 39 对的正式运行另登。

## 2026-12-24T17:14:02+08:00 | Codex | 步骤 03 失败保留、步骤 04 修正坐标系计划

- **`dadf515` 四格前置完成** 5090 补齐 `original_A`；四格模型签名一致，CPU control 和逐帧 replay 通过，独立 022 四格动作与位姿均通过，解析后的桥接 JSON 与旧 022 完全相同。见 [bridge_check.json](codex-024-rua/bridge_check.json)。`formal_n=0`。
- **`b36a4d3` 真实代理开发失败** 4090、`spatial_00_between_plate_ramekin__init4__s0`（非 39 对），两轨均 220 步，CPU 末态精确。Lockstep 11/11、Pace 9/9 请求被坐标边界拒绝，实际工具步均 0，不能验收。初始公开末端 `z=1.16441 m`，旧 022 位姿目标各轴只允许 ±1 m，直接传世界坐标导致原地目标也非法。模型还倾向于原地合爪，不应把语法通过当成运动通过。失败保留在独立目录，不作模型成绩。
- **修正（仍限开发）** 对所有任务固定使用平行于世界轴的工具坐标系，原点为世界 `(0,0,1)` 米。对目标和当前末端同时平移，保持 022 各轴 ±1 m、安全限幅、姿态、计费和物理步数，不改 022 代码或任务数据。提示解释世界方向、先接近再闭爪，不提供真值/任务坐标；固定 32 token 贪心和原工具语法。与原 022 在平移坐标下做逐步控制等价测试。相同开发对两轨必须各有实际非零空间或旋转控制、计费完整、末态精确才能通过，不以成功率筛选。任务 7–9 仍封存。

## 2026-12-24T17:16:22+08:00 | Codex | 步骤 04 结果与步骤 05 工具数值解析预检

- `b2d217a`：固定坐标系下 022 逐步等价、计费/拒绝与停止、白名单、冻结条件测试 4/4 通过。第二次非计分开发对已完成，Lockstep 11 次、Pace 8 次均产生**含小数的厘米位移**，被只接受整数的语法全部拒绝；两轨 CPU 末态精确但 0 工具步，仍为失败。不得在原日志上重解释或补算。
- 步骤 05：仅把三项平移参数的语法扩充为带可选符号、1–2 位整数、可选 1–2 位小数，仍是厘米，拒绝非有限数、指数、越界、多命令，角度仍为整数。保持第二轮提示原文（仍要求生成整数，SHA-256 `fa67bdf28db1d506467b1e1422f34bd1588ad655ae95ba20d723e0e79114aba0`）、权重、时钟、动作上限、控制器及验收不变，重新生成两轨。记录重复命令率与非零运动；不依据任务成败调整策略。若通过也只能表述为本地小型 VLM 代理案例，不能外推整个代理范式。

## 2026-12-24T17:19:58+08:00 | Codex | 步骤 05 结果

- 依据 `ab1ecc8`，本地 4090、BF16、Qwen3-VL-2B-Instruct、`transformers 4.57.6`、Torch `2.7.1+cu126`，开发对两轨共 19 次有效请求，Lockstep 220/220 物理步执行工具，Pace 156/220 执行、64/220 等待，两轨均独立 CPU 末态精确，任务均未完成。两轨各自只有一种响应，明显有重复动作退化。仅通过接口及计费，不表示已学会操作，不作为正式样本。保留 [开发对](codex-024-rua/smoke.json) 与 [两次失败](codex-024-rua/rejected_smokes.json)。原 022、开发工具、核心、校准、多模型与 Stage 8 组件共 32 项本地测试通过。
