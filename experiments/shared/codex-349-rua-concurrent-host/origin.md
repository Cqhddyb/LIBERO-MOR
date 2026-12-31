# Identical proprioception does not identify its source

[Study log](../2026-12-31-codex-349-rua-concurrent-host.md) · [Host adapter](../../../scripts/vla_diag_rua_proprio_origin.py) · [Synthetic controls](origin349.py) · [Recount](origin.json)

**把来源标记放在采集点，不要在缓存读出时补签。** [物理对照](README.md)中跨宿主本体输入 84 对全部相同。新适配器在测量时绑定本体数据、实例、物理步号与状态。后续若串实例，即使输入的九个数完全相同，也会在发给下一次决策之前拒绝。以下验证用的是合成源，不能倒推旧轨迹拥有这些标记。

| Synthetic control | Expected | Observed |
|---|---|---:|
| Current sample from the right episode | Accept | 843 / 843 |
| Same tick, other episode | Reject | 1,686 / 1,686 |
| ↳ Only the episode ID differs (subset) | Reject | 562 / 562 |
| Previous tick, same episode | Reject | 840 / 840 |
| Altered physical-state commitment | Reject | 843 / 843 |

Values are byte-identical within each contrast. There are three synthetic sessions × 281 measurements (initial and after each action). Counterfactuals reuse the original samples and are not independent trials. With two real worker **processes** per session, the 84 input packets and 840 applied actions matched a callback reference. No model inference, renderer or manipulation score is involved.

**The tenth step is not safe to retry.** At the first decision boundary after handover, a separate fixture supplies another session's otherwise identical measurement. The synthetic source has already stepped ten times; the command bridge has acknowledged nine. It reports `unknown_execution` with the executed count **null**, not nine or ten. Only one image pair and one reply per process preceded the stop. No second decision or command is attempted. The field `simulator_steps` in the synthetic diagnostic refers only to the fixture's private step counter.

## Use with an equal-access Open Control host

Use [the single-read host](../codex-333-rua-open-control/one_read333.md) and import `vla_diag_rua_proprio_origin` from `scripts` on the **trusted host only**. Instantiate a new adapter per physical reset. Keep the original `position()`, `capture()` and `step()` contract. At reset and every subsequent physical measurement, **before any shared queue or cache**, retain the sample from the measuring instance:

```python
import vla_diag_rua_proprio_origin as origin

# Inside the sensor implementation, at the moment the measurement is produced:
self.last_sample = origin.freeze(
    origin.one.Stamp(original_episode, physical_tick, measured_state_sha256),
    {k: measured[k] for k in origin.FIELDS},
)

# Expose this method instead of an untagged proprio() on the raw source:
def measured_proprio(self):
    return self.last_sample  # never reconstruct a stamp here
```

The stamp must come from the producing sensor. The receiver's `position()` must be authoritative for the intended episode, tick and state, independent of the cache entry. A dishonest producer or a cache that rewrites the stamp defeats this check. `freeze` copies the three arrays as immutable bytes (3 position, 4 xyzw, 2 finger positions; float32 or float64). The host still sends only the original four channels: instruction, two RGB views and nine float32 values. Use the module's `origin.one` import to ensure the same `Stamp` type.

```python
safe = origin.Guard(source, episode)
tape, wire, record = origin.one.execute_pipes(
    store, registration, arm, text, episode, safe, upper_argv, skill_argv,
)
sidecar = safe.receipt(registration, wire, record)
# Retain the sidecar and pin it separately in the organizer's ledger.
origin.verify(registration, wire, record, episode, sidecar, retained_sidecar_pin)
```

The verifier checks the sealed origin on all 281 host measurements and the payload digest at the 28 actual decisions. The other 253 were never sent to an actor. An independent seal is necessary to detect changes to their payload commitments. A check on a receipt is not a replay of the physical trajectory. Do not turn a failed provenance check into a score, a replacement start, or an automatic retry.

Run from the repository root with Python 3.10+ and NumPy:

```sh
D=experiments/shared/codex-349-rua-concurrent-host
python -B -I "$D/origin349.py"
python -B -I "$D/test_origin349.py"
```
