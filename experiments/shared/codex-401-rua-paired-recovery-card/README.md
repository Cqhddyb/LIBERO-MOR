# 给定正确顺序之后，失速能被发现、能被修复吗？

**[打开 2B 示例卡](2b/report.html)** · [逐对 CSV](2b/pairs.csv) · [机器可读卡](2b/card.json) · [可信端评分器](../../../scripts/vla_diag_rua_paired_recovery.py) · [在线回调](../../../scripts/vla_diag_rua_visual_recovery.py) · [登记](../2027-01-01-codex-401-rua-paired-recovery-card.md)

每个条件先确定正确的移动顺序，再把交还后的 1 秒分为正常与失速两种。**两种情况下都开反馈，和只在失速时开反馈，可以拿到同一物理成功率。** 因此卡片要求两种情况都实际运行，分开回答：有没有误触发、是否改变命令、能否挽回原动作一定会错失的机会。

以 [394 的 2B 记录](../codex-394-rua-visual-return/README.md) 为例：同一组的正常和受扰两次都要求开反馈；受扰时后续动作真的变了，但不切换本来也能完成。总共 8 对中 0 对选择性触发，6 个可挽回的机会无一获救。**不是 16 次新测量，也不是自主选顺序的成绩。** 这里的失速是命令失配，不是真实机器人关节锁死。代理不报告成功，独立物理裁判给出判定。

**[打开 8B 同包报告](8b/report.html)** · [逐对 CSV](8b/pairs.csv) · [完整卡](8b/card.json) · [与自主首步对照](../codex-399-rua-matched-visual-return/README.md)

两者给定顺序下收到完全相同的 16 个决策输入。正常均 8/8，受扰均 2/8，实际均 0/6 挽回，但 2B 在 1 对中两次都切换，8B 在 8 对中都不切换。不要把 8B 的 0 次误触发解释为更会判断故障。两边均为原始实测的条件子集，阶段与全体不可相加。将下面的 `--example 2b` 替换为 `--example 8b`，校验目录相应改为 `8b`。8B 摘要 `68ecba01a6e08591a42b42ab9000983173ff34ce59619b121e2996c50345b732`。

## 只复算和查看

仓库根目录，Python 3.10+，不需要权重、仿真器、网络或第三方包。`--out` 要求目录不存在；`--verify` 检查三个文件并拒绝多余文件。

```sh
python -B -I -S scripts/vla_diag_rua_paired_recovery.py --example 2b --out my-recovery
python -B -I -S scripts/vla_diag_rua_paired_recovery.py --example 2b --verify experiments/shared/codex-401-rua-paired-recovery-card/2b
python -B -I -S experiments/shared/codex-401-rua-paired-recovery-card/test401.py
```

2B 规范卡摘要 `9901b324956781fc815df235ef28b6886abe9993d38c31567ac6b2385352e391`。只有两处开发起点、四条原指令、两个交还位置；同一复位上的条件不能当作独立任务。这里消除了初始工具选择的差异，不能据此推断完整 RUA 排名、架构限制或训练暴露。

## 换成自己的视觉上层

1. 只替换决策器。把模型、模板和测量栈承诺为独立的 64 位小写十六进制 SHA-256 `ACTOR`。用 `python -B -I -S scripts/vla_diag_rua_paired_recovery.py --register --actor ACTOR` 获取可信端的 `registration` 和 `commitment`。先独立冻结两者。`registration.jobs` 含**私有裁判条件**，不得上传给模型。宿主按登记次序逐一永久核销，超时或中止保留，不能跳题或重试。本仓库封存的执行许可不授权第三方重发旧试次。
2. 由可信端复建两处初态和正确顺序的参考控制，见 [389](../codex-389-atlas-ordered-alignment/README.md)、[391](../codex-391-rua-post-return-actuation/README.md)。用独立目录和登记的 `key`，通过 `vla_diag_rua_visual_recovery.execute` 取真实动作和回执。`decide(text, frames)` 仅收到英文提示和三张按时序排列的前视 RGB8 字节图（256×256），只回严格布尔值；不得收到真值、场景元数据、物理状态、历史或时钟。`job.first` 就是正确技能编号，`job.tool` 是近远工具名。以 `base.wire.packet(text,frames)` 计算实际输入包并核摘要，计量完整往返。首次可变更动作是零基 160 或 440。模型声明、工具返回或仅复用旧图不能作为控制证据。
3. 每条物理记录的格式为 [391](../codex-391-rua-post-return-actuation/read391.py) 的 `key,host,wire,motion,replayed,replay_ns,state_blocks`，加上 `turn={header,packet,value,wait_ns}`。`header,packet` 是实测摘要，必须与登记一致，`value` 为布尔，`wait_ns` 为实际阻塞整数纳秒，范围 `(0,120000000000)`。实写具体动作、状态、图像与对应的 391 控制必须相同；独立进程按实写动作回放。`replayed=pin(motion)` 只在逐字复核后写入。用 `path.transport` 从三条原始动作带计算 `wire`，不能复制对照的提案时间。镜头读取、交还及过期权限拒绝都实记，`wall_ns` 包含问答和渲染，但不含独立回放。控制墙钟上限 240 秒，模拟 28 秒，停表问答不算真实部署节拍。
4. 保存 `{"registration":..., "records":[...]}`，按键排序、紧凑 ASCII JSON、禁止重复键与非有限值，末尾一个 LF。原件独立复核后给出不含末尾 LF 的 SHA-256 `SEAL`，以独立保存的承诺调用：

```sh
python -B -I -S scripts/vla_diag_rua_paired_recovery.py --ledger receipts.json --actor ACTOR --commitment COMMITMENT --seal SEAL --out my-audit
```

**限制。** 这是同一固定技能、物理轨迹、相机与控制栈的复核器，不是任意轨迹的评分器。无法复建相同动作带和图像时请另行登记面板；不能用旧值代填。无法从摘要恢复私有介质，亦不能仅凭自签账本认证真实推理或回放。`new_rollouts=0` 指离线核对未产生新动作。`null` 表示没有机会，不是零分。逐对判定使用起点、原始指令、交还位置和故障标志匹配，不按相邻行推断顺序。
