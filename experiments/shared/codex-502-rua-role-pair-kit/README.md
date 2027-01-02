# 同一张图换一个名字，代理会换目标吗？ / Two objects, two independent requests

这个读者适用于能在两个候选之间选择的**上层代理**。只要求评测方能独立记录，和模拟器、工具名、关节数无关。它不把选对槽位当作抓成功，不接收模型自报成功，也不会从一个微调阶段推断预训练见没见过物体。

[单文件 Python 3.10+，只需标准库](../../../scripts/vla_diag_rua_role_pairs.py) · [事前登记](../2027-01-02-codex-502-rua-role-pair-kit.md) · [人工计划](plan.demo.json) · [人工答卷](answers.demo.json) · [真实控制的分阶段证据](../codex-501-rua-bystander-transfer/README.md)

## 三分钟试用

从仓库根目录运行，也可以只复制脚本和两份 JSON。若使用统一入口，把 `python -B -I -S "$S"` 替换成 `python -B -I -S scripts/vla_diag_rua.py role-pair-audit`。

```sh
S=scripts/vla_diag_rua_role_pairs.py
D=experiments/shared/codex-502-rua-role-pair-kit
P=e052ca588895eb96e888c5d9d1e7e663befa269df5f34e8a20e10a57074a437a
L=a8ad456e614bf0b64ca6253ba33119b5cd628c7c6aaf498d31759bbca0b82cf2
python -B -I -S "$S" "$D/plan.demo.json" --pin "$P"
python -B -I -S "$S" "$D/plan.demo.json" --pin "$P" --answers "$D/answers.demo.json" --seal "$L" --text --out new.json
```

人工示例里 6 题可确认答对 3 题，另有 1 条未知，故最多 4 题正确；两问都答对恰好 1/3 个起点。一个未知出现在另一问已经主动弃权的起点，所以它不扩大成对上界。`--out` 不覆盖已有文件。省略 `--text` 输出 JSON。示例凭据为虚构占位，不是实验。

## 拿自己的日志测

1. **先由评测方固定计划，不给受测模型看。** 每个计划仅对应一个策略快照、一个操作和一个训练阶段。`version=role-pair-v1`，`actor` 为权重、输入、上层代码和配置的联合承诺，`operation` 为操作名。所有标识摘要为 64 位小写十六进制 SHA-256；计划和答卷本身按 `json.dumps(x,sort_keys=True,ensure_ascii=True,separators=(',',':'),allow_nan=False)` 的 ASCII 字节取摘要，不含换行。用独立保管的摘要校验，不要在验收时临时从待审核答卷采信其自带摘要。
2. **训练材料。** 不知道就用 `training: null`。否则给 `name, source, expected, complete, examples`，其中 `source` 是审计过的监督来源承诺，`expected` 是该阶段预期的样本总次数。只在完整核查后填 `complete: true`。`examples` 每项含 `reset, front, mask`（复位、实际送入的前视、同拍核验掩码的独立摘要），`objects, pixels`（两候选的固定身份和分割像素数，按负槽 / 正槽固定顺序），`take` 为正目标名，`protect` 是明确告诉策略要保护的另一物体名，未点名填 `null`，`count` 为相同训练行的次数。不要把裁判知道的名字填作监督。多于两个可选槽或名词歧义不适用。名字是精确实体 ID；别名须事先归一化。
3. **测试材料。** `pairs` 每项保留上述五个场景字段，换掉监督字段，改为 `requests`：按两个目标槽排列的两个独立请求承诺，绑定指令、复位、接口和预算。每张图只能出现一次，两候选前视均须至少 12 像素；若换一次指令同时换了图或技能权限，不可作为一对。复用训练图或复位直接拒绝；复用物对只标 `seen_pair`。完成后将规范计划摘要交给独立保管方。**策略只看当次正常观测与单条指令**，不看真值、槽位表、摘要、试卷顺序或另一条回答。
4. **答卷。** `version, actor` 同计划，`plan` 填计划摘要，`source` 为接收端日志承诺。`answers` 对每题明确给一行 `request, front, side`，顺序任意。`side` 为接收的整数 `-1` 或 `1`，可用 `"abstain"` 表示已知主动弃权，用 `null` 表示请求未发或观测缺失；禁止省略一行、把未知改成弃权或用成功标志替代选槽。保管好独立的答卷摘要后再给读者验收。
5. **读结果。** `by_role` 按正目标监督、可见且点名保护、仅看见、低于可见门槛、未在场或证据不足等分层。`counts` 在不完整阶段只能确证下界，零次改作 `null`，不能断言“从未”。`by_pair` 再区分两候选的角色组合与物对是否出现过。`both_correct` 要求两问都正确；`same_slot` 是两次都选同侧；`both_reversed` 是换了侧但两次都错。含未知的组优先计入 `missing`，其次才是主动弃权。`*_bounds` 是允许未知两端的逻辑界限，不是置信区间。12 像素只验证信号存在，不证明模型识别或使用了它。哈希不认证组织方、训练记录完备性或设备来源。

## 对已公开真实选择做异构复核

```sh
python -B -I -S scripts/vla_diag_rua.py example role-transfer --text
python -B -I -S "$D/check_roles502.py" --export new-role-ledgers
python -B -I -S "$D/test_roles502.py"
```

[映射结果](comparison.json)用同一份 501 证据，复核每次选择，而不是多跑了一次模型。四份计划各有 8 个起点和 16 道题，X/Y 指训练正目标池，B/U 是有无点名保护者。名字可由另一候选的反槽间接获得位置监督。完整 64 位中 37 个选择可核，其余 27 个保持 `null`；没有物理结果的已核选择仍可以验方向。按原定 16 个起点，B 的两问都对数在 6–13，U 在 0–7，不能由两组不完整区间推出总体优势。进一步比较请读 501 已关的过程判据，**不要把选对侧当成抓取成功**。导出只写计划和槽位答案，不含图、动作和模型。

## 只拿走离线工具

仓库根目录执行下面命令，可生成与发布一致的 14 文件 ZIP。解压后 `python -B -I -S verify.py` 可在无 Git、无网络和无模拟器的环境核对四份公开选择账本。仅用于评测选择记录，不含图片、权重或仿真器。

```sh
python -B -I -S experiments/shared/codex-502-rua-role-pair-kit/bundle502.py --expect bb31e8500a40698e2afd6846fc0b6f8536da61ab6eb099abf9da8eb81aef003d --out role-pairs.zip
```
