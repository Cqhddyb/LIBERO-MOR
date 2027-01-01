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

## 结果：频繁否决不等于会纠错

[受限 Qwen3-VL-2B-Instruct 的 128 个回答](turns.json) · [答卷](ledger.json) · [逐格查表](report.json) · [独立计数](verify458.py)

| 策略 | 批准 /64 | 选保持 /64 | 救回 /32 ↑ | 改坏 /32 ↓ | 查原分支严格 /64 | 同现场两提案全过 /32 | 同题四格全过 /16 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 上层，三图与提案 | 33 | 63 | 15 | 16 | 31 | 15 | 0 |
| 同一上层，附工具建议 | 36 | 60 | 12 | 16 | 28 | 12 | 0 |
| 恒批准 | 64 | 32 | 0 | 0 | 32 | 0 | 0 |
| 恒否决 | 0 | 32 | 32 | 32 | 32 | 0 | 0 |
| 恒保持 | 32 | 64 | 16 | 16 | 32 | 16 | 0 |
| 恒打开 | 32 | 0 | 16 | 16 | 32 | 16 | 0 |
| 直接按工具建议选动作 | 32 | 30 | 31 | 1 | 62 | 31 | 15 |

**相同的 32/64 可以来自完全相反的权限策略。** 例如恒否决救回 32/32 也改坏 32/32，恒批准两者均为零。实际受测上层不加建议时否决了 31 次，15 次救回、16 次改坏。在 31 个现场，它批准保持、否决打开（`AV`），另一个现场两种提案都批准（`AA`）。加建议后分别为 28、4 个。两条件都没有一个现场能不受提案影响地选打开。高位两提案全过 15/16 → 12/16，回落两提案全过始终 0/16；全过起点均 0/4，工具直接选则是 3/4。

只加建议的 64 格配对中，28 格两者通过、33 格两者失败，0 格救回、3 格由对变错。三个变化都出现在高位、提案打开、工具建议保持时：上层从否决打开改为批准打开，分布在两个起点。工具本身只有一个现场判错（两种提案共两格），上层在那里两条件都选对。不能把三格的下降归因于工具传递了错误动作，也不能据此断言大模型普遍不会用工具。建议文本、布尔编码和固定动作词表都可能影响选择。工具参照的 62/64 是 31/32 个现场各计两种提案，不是 62 次新的独立成功。

单次 CPU 离线服务，128 问总往返 819.970 秒，含生成 819.765 秒。下中位往返 6.440 秒、P95 为 6.847 秒。没有在环动作、等待期间的物理或新的渲染；不要把离线时间当作 Pace。

### 复核或交自己的上层答卷

```sh
D=experiments/shared/codex-458-rua-skill-veto
python -B -I -S "$D/verify458.py"
python -B -I -S scripts/vla_diag_rua_skill_veto.py example
python -B -I -S scripts/vla_diag_rua_skill_veto.py score --ledger "$D/ledger.json" --actor 3514a2402a8992e927139586491cb542b9be6602ce04e61dd49342636a989fdb --seal 1f85679b614464eb772e488730dd8581709d5290a2cd2a046124183008ebd23e
```

`verify458.py` checks the published seals, reads each question's proposal and recommendation condition from the actual prompt, matches each three-image tuple to 443, and independently recounts outcomes from the two branches. The CLI prints a short JSON report; add `--full` for rows. `example` reconstructs archived worker receipts. `score` checks an externally committed answer sheet, **not** model identity, input delivery or execution. It does not inherit the example's timing or count of new calls.

For another supervisor, an authorized organizer must supply the admitted images, withhold the outcome labels, and commit the actor and run separately before scoring. Use exactly `{"plan":PLAN,"actor":ACTOR,"answers":{HEADER:true,...}}` with all 128 distinct `registration[].header` keys from the pinned plan. `ACTOR` is an independent 64-character lowercase hex commitment; `PLAN` is `28e3b42c50e16c11067360d169e00dafe5afce1261b44bf4f6459b08007d14c8`. Keep `SEAL` separately: SHA-256 of the sheet encoded with `json.dumps(sheet,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')`, no final newline. Replace `--ledger`, `--actor`, `--seal` together. Recomputing a digest for a changed sheet is not external authentication. Never put raw images or a policy executable in the answer sheet.
