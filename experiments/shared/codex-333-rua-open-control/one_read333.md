# One decision, one fresh pair, two recipients

[Host API](one_read333.py) · [Minimal source](single_example333.py) · [Rejection examples and two-process test](test_one_read333.py) · [Physical readback study](readbacks.md) · [Binary protocol](../../../docs/vla_diag_rua_open_control.md)

**中文快速接入**：适用于上层和技能拥有相同观测权限的连续控制对照。每次复位新建一个 `source`，只实现下方四个方法。每十拍采一次双图，同一份不可变输入交给两个工作端。图像来自不同回合、只错一台相机、读取中物理前进、同一命令前缀出现不同输入，均拒绝。不要跨拍复用图像，也不要通过重拍修复首次读取。接入自检不计任务分，真实任务需要另做物理回放和裁判。

## Try it locally

Use a source checkout, Python 3.10+ and NumPy. No GPU, model, simulator, network or previously recorded private files. Write to a **new** file. Persist the plan and seal separately from the receipts in a real evaluation.

```sh
D=experiments/shared/codex-333-rua-open-control
python -B -I "$D/single_example333.py" --out synthetic-read.json
python -B -I "$D/one_read333.py" synthetic-read.json \
  --plan 4dd2539228e941010ca1c9df5521ea1bcd818f7d2144d0f035c3751d83317bba \
  --seal 7ba9c4535e061f970b2e088843a5c0df4325d8834d308fd8e321e39efb593f04
python -B -I -m unittest discover -s "$D" -p 'test_one_read333.py'
```

The deterministic example uses an invented clock. Expect 112 front/wrist pairs for 224 deliveries, and the first difference between Hybrid and Takeover at tick 10 for writer identity, tick 13 for actual command. The same test with two fresh worker processes per arm checks decisions against the in-memory example, **not** equality of elapsed time. A separate test runs three isolated synthetic sources concurrently with content that stays constant across decisions. This does not qualify a real simulator for concurrent use.

## Implement a trusted source

Keep one source per reset. Bind the private `episode` digest to the organizer's **actual reset**, not just a scene or instruction. Use different identities for four physical instances even if they reproduce the same handover. Never pass them to a worker.

| Source callback | What it must return or do |
|---|---|
| `position()` | `Stamp(episode, tick, state)` from the evaluator. Tick counts actual physical steps after handover, not the number of requests. `state` is a lowercase SHA-256 commitment of the physical state, excluding session identity and wall time. It must be comparable across matched arms. Do not step or render here. |
| `proprio()` | Exactly `robot0_eef_pos` (3), `robot0_eef_quat` (4, xyzw), `robot0_gripper_qpos` (2), floating arrays in the original convention. Do not query cameras. Use the actual state at this tick. |
| `capture()` | One tuple of `Image('front', front_stamp, front_rgb)` and `Image('wrist', wrist_stamp, wrist_rgb)`. Use each acquisition's original stamp, **never restamp a cached frame**. Both arrays must be stable uint8 HWC RGB at 256 × 256 until copied. Disable implicit image production in `step` and all other callbacks. |
| `step(command)` | Apply exactly one unmodified 7D float32 command, advance physics by one tick at 20 Hz, retain the new readings for subsequent calls. No reset, image request, interpolation, implicit retry or mutation of the input. Return value ignored. |

`position()` is checked before and after measurement, around each pair and before action dispatch. The host copies both images, logs their digests and compares them to the original packet at both actor boundaries. The verifier checks all 281 state commitments per arm, including the reset, and requires agreement through each common action prefix. Different actions can legitimately give different later inputs. Equal pixel bytes at successive ticks are allowed: fresh samples need not change.

### Connect the actors

Use the original registration and four-arm order for one new request. The following lives on the evaluator, with `reg`, `text`, independently reset `source`, `episode`, worker argument lists and an existing evaluator-owned `store` supplied by the organizer:

```python
import one_read333 as one

# One arm only. Reserve globally before process launch. A spent key stays spent.
tape, wire, record = one.execute_pipes(
    store, reg, arm, text, episode, source, upper_argv, skill_argv,
)
# Keep the applied tape private for independent physical replay.
# Append wire and record in the same order and preserve their seals.
```

`execute` accepts two trusted callbacks instead of worker argument lists. Use `execute_pipes` for the [existing binary protocol](pipes_guide_v1.md). The two actors only see the UTF-8 instruction, a front/wrist pair and nine float32 state values. Do not use this equal-access route when the actors require different permissions. Never run untrusted submissions without independent process isolation and a hard watchdog. Failure before launch must be covered by the organizer's reservation, not only the local spent file. Preserve `oc.Interrupted` and `open_pipes333.BadExit` records, and never retry a failed acquisition or unverified shutdown.

After **all** four arms, retain the original `control = dict(registration=reg, arms=wires)` and `doc = dict(control=control, records=records)`. Check `one.verify(doc, registered_plan, retained_seal)` against independent commitments. Do not accept a participant-supplied seal as proof of provenance.

- Wall time includes sensor reads, packet construction, both actor calls and command dispatch. Camera time includes the pair callback, copying and image digests. It is inside packet time, which is inside control wall time. Actor waiting includes the host-side per-recipient channel instrumentation. Do not sum overlapping timers. Process setup, final receipt checking and exit verification are separate.
- Stamps are evaluator evidence, not proof a backend is honest. A source that silently cached old pixels and relabeled them, spent extra internal draws or lied about physics can defeat these checks. Independently validate the instrumentation on the host. Keep all component records private unless explicitly cleared; hashes are not anonymization.
- The four-arm reader returns `score=null` and `physical_replay_verified=false`. Require separate replay and task judgments before the [paired diagnosis](paired333.md). The earlier [rejection](../codex-339-rua-visual-handover/motor.md) remains a rejection.
