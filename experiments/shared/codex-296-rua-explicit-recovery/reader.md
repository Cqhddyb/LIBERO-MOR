# Explicit recovery after a skill returns / 交还与重试复算

Use Python 3.10+ standard library from this extracted folder. No model, GPU, simulation package, private RGB archive or network is needed to **verify** the measurements.

```sh
python -B -I -S recovery.py verify
python -B -I -S rotations.py
python -B -I -S simulator.py
```

1. `recovery.py` checks 7,200 new decisions on matched inputs. It compares both checkpoints with each other, their original first selections and four measured physical continuations. It checks raw scores and event windows against the saved results. **Not** an online agent run. `rotations.py` prints every transfer row. See [results and denominators](experiments/shared/codex-296-rua-explicit-recovery/README.md) and [all counts](experiments/shared/codex-296-rua-explicit-recovery/card.json).
2. `simulator.py` runs the synthetic callback example with a separate JSONL process. See [your own simulator](experiments/shared/codex-296-rua-explicit-recovery/portable.md). It does not use the archived measurements. The older [fixed host](fixed-host.md) illustrates reporting rather than issuing an explicit retry.
3. `recovery.py images dev` prints a manifest of hashes only. Only a trusted operator with matching authorized images may start a new participant on those exact questions. Run `recovery.py run dev PROFILE ZIP NEW_DIR WORKER...` and `recovery.py grade dev PROFILE NEW_DIR/answers.json SEAL` before repeating in a different folder for `transfer`. PROFILE is the precommitted participant digest. SEAL is the previous host output. An external grade cannot borrow the published first choices, attest the weights or prove where the answers came from. Do not expose the judge, recordings, logs or results to the worker.

**中文速查**：先看 `paired_both`（同一句指令，两种交还均判断正确且有物理搬运证据），再看 `+ / -`（相对保持原计划的挽回与损失）。逐轮列出四种选项顺序，不取最佳。`invalid` 是该轮引用数，复位图在不同初始投放之间共用回复，不能当作新增调用。每个动作片段都保留原 280 拍预算，模型等待时间不能代替真实在线总耗时。
