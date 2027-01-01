# RUA 评测复核页：什么时候该接管？

**[离线诊断页](report.html)** · [复算器](report418.py) · [报告与来源摘要](manifest.json) · [预登记](../2027-01-01-codex-418-rua-fairness-report.md) · [评测自己的策略](../../../docs/vla_diag_rua_start.md)

下载或在仓库中直接打开 `report.html` 即可。单文件，不联网，不加载策略或仿真，无需安装第三方库。它显示的是已完成的校准与测量，不能作为新策略的分数模板。

- [413 现场判断](../codex-413-rua-live-takeover/README.md)：8B 在固定预算内决定是否重推，32 局实际执行。交权、下一块实写、提前接管与救回各有分母。
- [415 传感器对照](../codex-415-rua-live-sensor-controls/README.md)：同一批现场决策点，96 次新增判断，后果查两条已实跑后续，零次新增执行。缺读数时一律接管，单看可救机会会掩盖正常任务损害。
- [416 命令通道](../codex-416-rua-translation-gain/README.md)：同一学习控制器，两路在持续 40 拍的平移减半下，输入、提案、实际送达、接触与判分一致。不是 8B 的成绩。
- [417 工作面迁移](../codex-417-rua-surface-transfer/README.md)：同一个只在 study 拟合的小控制器，三个未参与拟合的工作面同为 0/32，但是选对方向的次数是 8、8、30。还可以用[同起点交叉重判](../codex-419-rua-cross-judgment/README.md)检查同一组中是否出现过另一条指令所要求的动作。

不把不同面板、同一起点的反事实或两条控制路径加总。锁步计时不是持续推进的实时 Pace。按原始计划、公开回执和来源摘要核一致，不能由这些材料单独认证私有工作端、模型或原始介质。

## 从 Git 证据核验

在仓库根目录执行，Python 3.10+ 标准库。可选 `--pairs-zip pairs.zip` 指定已核验的 402 归档，否则从版本库重建。`--check` 不写文件；改为 `--out new.html` 可另存一份，不覆盖已有文件。

```sh
python -B -I -S experiments/shared/codex-418-rua-fairness-report/report418.py --check
python -B -I -S experiments/shared/codex-418-rua-fairness-report/test418.py
```

预期 HTML 的 LF 字节 SHA-256 `d8a55ada3f38eb7178b0a7f7e8c4c8e28da0fe25c7476a18a5e213ebf991553d`，12,713 字节。
