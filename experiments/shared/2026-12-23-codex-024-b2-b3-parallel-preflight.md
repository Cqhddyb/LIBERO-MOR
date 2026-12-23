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
