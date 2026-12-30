# Side delegation: check a held-out target contrast / 目标留出与排除法

This is an offline evaluator, not a simulator or a downloadable training set. Python 3.10+, standard library. No sensor arrays, action arrays or model files are included. Keep evaluator files out of the agent process.

```sh
python -B -I -S score.py verify
python -B -I -S score.py template decisions.json
python -B -I -S score.py grade decisions.json
```

`verify` checks the two recorded upper-level controls, physical replay receipts, visibility refusal list and sampled supervision. `template` creates a **new** JSON object. It is an all-`INVALID` control. `grade` requires exactly one answer for each of the 90 accepted packet digests. A value is `negative`, `positive` or `INVALID`. A missing, extra, repeated or unsupported key/value is an error. `INVALID` earns no success, is reported separately and does not count as a measured physical failure. The six refused questions are not issued or scored. The returned bounds are counts on the full planned roster, not confidence intervals.

**New logs.** Only grade the identical handovers. A trusted host should authenticate the camera, checkpoint and decision log before grading. For each accepted frame offer the English instruction and only the 96×96 first-hit ray distances (metres, zero for a miss, row-major little-endian float32). From the caller's perspective `negative` and `positive` pick the object on that side of the workspace y axis and delegate placement in the wooden tray. Do not send IDs, the order of queries, object masks, action scores or the other instruction to the worker. The host, not the worker, computes:

```python
import json
from hashlib import sha256
sensor = sha256(depth_bytes).hexdigest()
key = sha256(json.dumps([instruction, sensor], separators=(',', ':'), ensure_ascii=True).encode()).hexdigest()
```

To regenerate camera inputs locally, the repository's `capture297.py` and `missing297.py` require the reference stack and licensed local assets. The archive can **verify** the published receipts but cannot reconstruct images by itself. The grader checks keys and the archived physical branches, not the honesty of a new worker. Do not use the public answers or policy-facing labels in an exam. External results have no inferred training exposure or claim of object novelty. Each new worker must establish its own supervision history.

**中文。** 复算只需标准库。外部日志必须来自同一传感器与同一批起点；宿主自行鉴别权重、相机和外部答卷。只向上层传单题指令和深度图，一次只能选一侧委托放入托盘。禁止向模型开放裁判文件、掩码、侧别真值、训练组别或同图另一问。分开报告单题成功和同图换目标后两题全过。若两种新名字都触发同一个默认动作，单题仍有可能成功，不能当成认得两个名字。正式 48 起点验证未过完整性门禁，缺测审计仅覆盖 45 个；上下界不能当作完整成绩或抽样置信区间。
