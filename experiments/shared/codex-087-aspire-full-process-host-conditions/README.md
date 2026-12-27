# Codex 087 · ASPIRE 全过程宿主扰动能力扩展

本实验把 Codex 080 的 26 条全过程条件与 Codex 083 的可执行宿主代理、Codex 082 的 ASPIRE admission 表合并为一张**能力矩阵**。

重要边界：`host_executable_unit_tested` 只表示宿主变换和 receipt 路径经过单元测试，`bridge_registered` 只表示 ASPIRE bridge 有显式登记；二者都**不表示已经完成真实 RUA 物理评测**。真实结果仍要求私有 `policy/aspire` bundle、外部服务健康、RoboRSIBench run、独立物理 checker 与 CPU/no-render replay。

## 已推进到 host proxy 的条件

- 视觉：`vision_occlusion`、`vision_gaussian_noise`、`vision_brightness`、`vision_compression`；
- 语言：`language_paraphrase`、`language_ambiguity`、`language_distractor`、`language_typo`；
- 本体：`proprio_joint_state_noise`、`proprio_missing`（明确 zero-fill，不声称真实传感器缺帧）；
- 执行/输出：`execution_action_delay`、`execution_action_noise`、`execution_action_dropout`、`output_stale_action`。

## 仍然阻塞的条件

运动/失焦模糊、阴影/水花、相机外参与抖动、本体末端位姿噪声、世界中途干预、世界干扰物、提前开夹和未见物体 OOD，仍需要真实 renderer/world sidecar 或曝光证据，不能由通用 API 代理伪造。对这些行，矩阵会同时写 `bridge_registered=false` 与 `host_executable=false`，避免把登记项误读成可执行结果。

## 生成矩阵

```powershell
python experiments/shared/codex-087-aspire-full-process-host-conditions/build_host_capability_matrix.py `
  --out artifacts/rua/codex-087/aspire_full_process_host_capability_matrix_v1.json
```

运行测试：

```powershell
python -m unittest discover `
  -s experiments/shared/codex-083-rua-aspire-host-condition-proxy -p "test_*.py" -v
python -m unittest discover `
  -s experiments/shared/codex-082-rua-roborsibench-aspire-operational-bridge -p "test_*.py" -v
```
