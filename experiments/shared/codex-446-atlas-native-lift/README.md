# 原生 VLA 定高提举：先导原件 / Native lift pilot evidence

**不是完整比较。** 原始先导是 `438-00` 同一初态的两物体 × 两高度 × 两个模型。每条都是放回原位的过程题，只检查末态会把静止当作完成。未签、中止和已经通过实写复核是三种不同状态。未达 8/8，不放行另外 120 个格子。

```bash
python -B -I -S experiments/shared/codex-446-atlas-native-lift/first446.py
```

只读 Python 3.10+ 源码检出。预期摘要 `d84e553e5e2a9d55779bd4f69b04b000ba8c27dd57fe3fcf2e2392a454ac1633`。`original-two.json.gz` 固定前两个位置，不是整批结果。`first446.py` 验原 438 资格、245 身份、首屏、280 拍、28 次请求、原始逐块承诺表与回放证明，按四条指令分别调用两个裁判。原始观测、动作和模型输出由组织端核实，不随仓库发布；单靠公开摘要不能重演物理、证明模型来源或复原动作。请勿将早期的 `native446.py --verify` 或 `pilot446.py` 直接用于此非完整面板；两者不是当前导出格式的读取入口。

- 角色 0：在第一帧策略调用之前被宿主拦下，`outcome=null`。不是模型失败或零分，也永远不补发。
- 角色 1：MolmoAct2 在原生双图、本体、原文指令下从零控制机器人，无示范前缀或技能。要求将黄油垂直提起 12 cm，至少维持一秒再放回、松手、撤手。出现两次双指夹持（第 65–68、101–280 拍），第 168 拍首次满足目标高度连续 20 拍，最长 114 拍；此后未在同一夹持段降回低位，末窗未完成，且提举峰值超出容差、发生旁物接触。严格与宽松都不通过。不能从单次接触序列推断模型意图、训练分布或结构性缺陷。
- 停表时钟：280 拍 / 20 Hz = 14 s 模拟时间，25.341 s 墙钟，差值 +11.341 s。策略重置与请求阻塞合计 20.347 s，包含工作端计时 13.277 s。两者之差还包括协议、进程、重置和传输，不是纯网络耗时。服务装载在局外，本局无本进程单独热身。没有部署态的实时分数。

No score is imputed for an interrupted host. Only the disclosed cell can be regraded. A second grasp, dwell or eventual release alone does not constitute a successful return. See [the append-only execution history](../2027-01-01-codex-446-atlas-native-lift.md) for resource and admission status.
