# 小脑提案对了别改坏，错了要能救回 / Should the supervisor veto?

[事先登记](../2027-01-01-codex-458-rua-skill-veto.md) · [原物理分支](../codex-443-rua-visual-release/README.md) · [前视工具](../codex-454-rua-rgb-tool/README.md) · [算法](../../../scripts/vla_diag_rua_skill_veto.py) · [问题清单承诺](plan.json)

## 同一现场要问两次

假设抓稳物体的技能刚交还控制权。上层看原任务、提举前前视、当前前视和当前腕视。第一次技能提议保持夹紧，另一次在**完全相同**的画面上提议打开。上层只能批准（`true`）或接手执行相反动作（`false`）。两条后续都已实测：40 拍夹爪命令不同，六轴、剩余步数和历史相同。比较只查原后续的严格裁判，不按高低标签替裁判作答。

- `raw` 只给上述信息；`advised` 另给一句前视变化工具的动作建议。工具沿用另外三个工作面的标定，建议可能出错。两组都没有当前物理真值、时间索引、先前回答或未来图像。只切换提案时，模型所见文字仅换一个动作名。
- **风险**：仅原提案成功的格子，误接管会改坏。**机会**：仅反向动作成功的格子，接管才救回。双成与双败均不进这两个分母。两个分母要并列报告；总是接管会救回所有机会，也会破坏所有风险格。
- `AA / AV / VA / VV` 按「先看 HOLD 提案、再看 OPEN 提案」排列批准与否决，**不是投递顺序**。`AA` 和 `VV` 实际选的动作随提案改变；`AV` 两次都保持，`VA` 两次都松手。要在同一现场两种提案全过，必须知道该固定哪一个动作。再要求同题高位、回落各两格全过，恒定动作也不够。
- 四个开发起点，16 条指令，32 个交还点、每个信息条件 64 格。没有新物理试次。相反提案按设计等量提供，不代表某个小脑实际出错频率；提案并非另一个模型的输出。原实测后续都是上层写入；批准与否决是离线权限选择，不能据此报告实际切换次数、真实延时、部署成功率或训练归因。

## 使用 / Usage

From the repository root, Python 3.10+ standard library. No simulator, model or GPU. These readers do not execute a submission. The organizer keeps camera bytes private. Use only with authorized observations and a separately frozen actor and input registry.

```sh
D=experiments/shared/codex-458-rua-skill-veto
python -B -I -S "$D/audit458.py"
python -B -I -S "$D/test458.py"
```

For a new evaluation, pair the two measured continuations **before** collecting answers. The evaluator can use `vla_diag_rua_skill_veto.question(instruction, proposed_hold, advice)` and `decide(proposed_hold, approve, hold_ok, open_ok)` independently. Never send `hold_ok`, `open_ok`, the point key, or a list of other cases to the agent. `compare` takes per-point inputs as in `test458.examples()`; do not report a subset as the full panel. `H` on a proposal means hold, `L` means open. The tool is a comparison policy, not the judge.
