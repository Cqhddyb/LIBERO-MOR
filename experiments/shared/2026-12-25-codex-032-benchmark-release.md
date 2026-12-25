# AT10 / Codex-032 Benchmark Release Manifest

## 2026-12-25T00:00:00+08:00 | Codex | AT10-benchmark-release-manifest-v1 · 预登记

- **目标**：把已经独立验收的十模型共同结果、四任务族核心套件和 Atlas 扩展场景正控收束成一个公开可复算的 release manifest。该步不新增模型调用、不改冻结分母、不触碰 `libero_object` 任务 7–9，也不把未运行的 Avavla/RoVLA 写成完成结果。
- **输入证据**：`codex-024-b3/ten_policy/` 的 10 模型 `table1`/`table2`/cards/audit；`vla-diag-multimodel-and-pace/multimodel_audit_manifest.json` 的 8 模型基线；`codex-031-atlas/census.json` 与 `dual_census.json` 的 180 语义图、360 双转移正控；`artifacts/model_io_contracts.json` 的 12 模型契约与待测列表。
- **验收**：独立脚本必须复核十模型审计、每张卡和主表的字节哈希、四族核心 manifest 哈希、Atlas 180/360/348/345 计数、sealed holdout 状态，并将 10 个 completed 与 2 个 pending 模型分开列出。缺少证据的模型、条件或 RUA 结果不得进入 completed 列表。
- **证据边界**：正控场景 bank 只证明物理可行性与验证器覆盖，不证明 learned policy 成绩；release manifest 不新增分数，不合并 RUA，不声称 12 模型已经全部跑完。
- **资源**：纯 CPU/文件审计，禁止访问 `5090D-2/3/4/5`、`5090-12/13/14`，不停止其他用户进程。
