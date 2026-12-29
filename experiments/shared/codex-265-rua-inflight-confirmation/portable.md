# Check ambiguous step confirmations in a Direct / Hybrid host

From a fresh extraction, Python 3.10 or newer, no simulator, GPU, checkpoint or network:

```sh
# Recount the published physical control with the standard library only.
python -B -I -S verify.py
# Also test the reference host against a synthetic backend. Requires NumPy.
python -B -I verify.py --synthetic
```

The first command checks file digests and two independent registers (host and evaluator) from four simulated workspaces. The second adds 50 synthetic transport controls. Neither evaluates your model, your host, or a running robot. Obtain the archive digest from a trusted source before extraction. Checksums here detect accidental changes; they cannot establish provenance on their own.

## Integrating a trusted host

In an isolated test process with NumPy, from the extracted folder or repository root:

```python
from scripts.vla_diag_rua_inflight import self_check
from scripts.vla_diag_rua_deadline import CommandWindow

print(self_check(factory=CommandWindow))  # replace with your own trusted factory
```

Implement the `CommandWindow` constructor and `issue`, `submit`, `status`, `tick`, `grants`, `availability` contract; the included reference is executable documentation. Use a fresh host for every test. The host chooses the writer and handles tickets, not a model. Use only the supplied synthetic step callback; **never connect this fault injector to a robot**. Do not inspect the callback closure or derive the verdict from the order of the probes. The reference returns 24 matched fault pairs and two outer-reply controls. A nonconforming adapter must fail before it is used to record results. Test other host properties separately.

At the middle block's k-th callback, acknowledgement can stop either before or immediately after the physical step. Both must report `executed=None`, acknowledge exactly k−1 middle ticks, close the episode, and give no control back to another writer. This fixture has one serial callback in flight, no buffering, and no backend retries: the actual count for that block is either k−1 or k. **Do not apply this upper bound to asynchronous queues.** The final control discards a normal whole-block reply. Only a trusted lookup of the original ticket showing completion permits a new suffix. No command is ever sent twice. This interface does not implement durable recovery across a host restart.

## 中文接入

解压后先执行 `python -B -I -S verify.py` 复算原测量，再用装有 NumPy 的环境执行 `python -B -I verify.py --synthetic` 做参考宿主检查。接自己的宿主时，仅把上面的 `factory` 换成与 `CommandWindow` 接口相容的可信实现。在隔离进程中用测试提供的假步进，绝不连接真实机器人。不要让模型读取票据、异常注入位置、评价端状态或关节证据。

把“进入回调”“已确认”“实际执行”分开记。发生步内异常时，不能把未知强行当成零步、完整动作、已交还或模型失败，也不能补发原动作。整块执行完而上层回复丢失是另一种情况，只有原票明确证实已完成才可发下一块。此测试只覆盖单一串行回调，不替代摄像头、裁判或决策能力检查。
