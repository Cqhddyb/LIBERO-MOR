# Which part of the observation changed?

**哪些数据变了，和为什么变化，是两个问题。** 每次决策只采一对新图，两方读取同一份不可变输入。记录器从已交付的文字、前视图、腕视图和本体状态字节分别计算摘要，不二次读取相机，也不改动作。没有分通道证据时，即使确认整包不同，也只能报告「通道未知」。

## Check an installation

From a source checkout with Python 3.10+ and NumPy, no GPU, simulator or model:

```sh
D=experiments/shared/codex-333-rua-open-control
python -B -I -m unittest discover -s "$D" -p 'test_packet_channels333.py'
python -B -I "$D/check_hold_channels333.py" --public
```

The synthetic test covers all 16 combinations of changed channels. The instrumented and original fixtures each fetch 28 camera pairs per trial, not 56. Their receipts match under the synthetic logical clock. Hashing has a real cost: keep both callbacks **inside** the measured interval, use the same instrumentation for all permissions, and do not subtract this time.

## Wrap the host, not the participant

The [example](test_packet_channels333.py) uses the [trusted callback contract](portable.md). Install the [recorder](packet_channels333.py) outside the participant, around the trusted functions that receive the original `Packet`. An untrusted submission must never receive the log, grant state or the other actor's result.

```python
import packet_channels333 as pc

upper_log, skill_log = [], []  # new lists for each complete arm
tape, wire = pc.oc.execute(
    store, registration, arm, text, initial, step,
    pc.instrument(upper, upper_log), pc.instrument(skill, skill_log),
)
record = pc.bind(registration, wire, upper_log, skill_log)
seal = pc.pin(record)  # retain independently, alongside the original wire seal
```

`bind` validates both lists against all 28 calls, the ordered four-channel packet digest, instruction and the arm receipt. Secure the records as private evaluator evidence. Digests can identify repeated data and are not anonymization. This checks the host boundary; it does not prove that a remote process used what it received or that the simulator rendered a fresh frame. Preserve delivery, clock, actuation and replay checks separately.

After verifying both original wire receipts against their own trusted seals, compare **different permissions of the same registered request**. Here `before` and `after` are the left and right records, not successive ticks:

```python
report = pc.prefix(registration, wire_c, wire_d,
                   before=record_c, after=record_d,
                   before_seal=seal_c, after_seal=seal_d)
```

The reader checks packets through the query that produced the first different applied command. It does not compare later observations from divergent histories. `channels` lists every changed component. If only whole-packet evidence exists, omit the unavailable records and seals: a changed packet then has `channels=null`. An incorrect or incomplete supplied record is rejected. The report is **not** permission to score a mismatched pair.

## What the validation can and cannot identify

| Earlier 339 sensor intervention | Packets | Scheduled | Whole packet differed | State differed | Front / wrist / instruction differed |
|---|---:|---:|---:|---:|---:|
| One stale y reading | 448 | 16 | 16 | 16 | 0 / 0 / 0 |
| Two stale y readings | 448 | 32 | 32 | 32 | 0 / 0 / 0 |

The public command checks whole-packet changes from the [sealed sensor run](../codex-339-rua-visual-handover/hold.md). It reports 48 changes with unknown channel. The [custodian summary](hold-channels.json) also used the retained, private live state and image commitments for that run. We reconstructed the delivered bytes from its registered source ticks and checked the original wire and independent hand trajectories. Only that additional evidence localizes all 48 changes to proprioception. This is a validation of the recorder's format against old evidence, not a new model evaluation or an independent image replay.

The [rejected motor comparison](../codex-339-rua-visual-handover/motor.md) is a different experiment. It did not retain such evidence for every decision. Its eight conflicts are **still unlocalized**, not automatically sensor or camera failures.
