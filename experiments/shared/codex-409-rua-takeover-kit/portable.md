# 接管还是继续？ / One-shot takeover kit

此包只供可信评测端使用。不要把题册、旧账本、脚本、参考动作、顺序、条件标签、真值或另一种输入方式交给受测者。Python 3.10+ 标准库。示例与复算不需要 GPU、环境或权重。将下文的 `PANEL` 换成从发布者独立取得的题册 SHA-256，不能只信任包中自报。解压后在本目录内运行：

```sh
python -B -I -S test409.py
python -B -I -S takeover.py --pin PANEL --html audit.html example > audit.json
python -B -I -S takeover.py --pin PANEL register ACTOR
```

`ACTOR` 为模型、权重、预处理、工具适配、解码设置等完整身份的独立 64 位小写 SHA-256。另行保存 `register` 输出的 `commitment`。示例用归档身份，不能作为新身份提交。不准把同一策略换名、改配置或另建存储以重复作答。

## 新上层

同一提示，两种工具编码：true 不一定代表接管。每个 `exchange` 只给上层一份原始输入，要求无历史。每题只可返回 `b'{"feedback":true}'` 或 `b'{"feedback":false}'`（可有单个末尾 LF），不能用文本猜测或修补 JSON。严格二选一，不是开放式代理能力。工具菜单不接受物理反馈，不能做第二次猜测。

```python
import takeover as host

panel = host.read(host.HERE / 'panel.json')
# ACTOR, PANEL, COMMITMENT and STORE must come from the evaluator, not the participant.
ledger_path, seal = host.run(panel, PANEL, ACTOR, COMMITMENT, STORE, load_frames, exchange)
```

- `load_frames(decision)` 在可信侧按第 160 拍后原始观测包的 SHA-256 读取三张原始 `bytes`：120 拍后前视、160 拍后前视、160 拍后腕视。每张 256×256×3 原始 RGB8、行优先、不编码。每个决策点缓存一次；在发题前对全部题面、帧和输入包逐字节检查。**ZIP 不含原图**。真实评测必须有经授权的 406 评测端数据或逐字节匹配的可信重建；不能用示意图、反推图或别的复位代替。
- `exchange(packet, seconds)` 由评测方对隔离的模型进程实现。输入是 ASCII JSON 头（`prompt`、三帧 `frames` 摘要）+ LF + 三张 RGB。不要传额外信息。评测端需在独立环境强制执行 120 秒硬限，禁止跨题记忆和读取评测文件。包内精确计时并拒绝超时结果，不能强制终止恶意回调。`test409.py` 有不调用任何模型的合成示例。
- `STORE` 是评测方维护的包外、已存在、不可更换的持久存储根目录。首次签发前独占身份和输入键；`STOP` 文件阻止后续发题。任一失败、未知或中断不重试，不估算未完成分数。执行后单独保管输出路径、收件 SHA-256 `SEAL`，在另一进程复算。输入、等待和答复摘要不能单独证明第三方实际运行。整份复制旧记录不会因改名或重排而成为新测量。

```sh
python -B -I -S takeover.py --pin PANEL --html result.html score LEDGER --actor ACTOR --commitment COMMITMENT --seal SEAL > result.json
```

每个决策点按实测继续与重推两支查表，并非新的闭环。重推只能重复上一段，被动等待不会自动加预算。完整稳健命中要求正常、受扰以及两套编码四格都正确。恢复按继续失败但重推成功的机会计算；损失按继续原本能过、重推反而失败的机会计算。可恢复与不可恢复不是固定的故障属性，只对这两条已实测后续有效。`null` 表示无相应机会，不是 0%。
