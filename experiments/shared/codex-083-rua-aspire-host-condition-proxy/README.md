# Codex 083 · ASPIRE host condition proxy

This package turns the host-owned condition contract into an executable seam for
RoboRSIBench/ASPIRE. It is intentionally independent of the private
`plugin/RoboRSIBench` checkout and uses structural duck typing so it can wrap the
object-shaped API exposed to an ASPIRE Worker without importing policy code.

## Implemented hooks

- `vision_occlusion`: masks RGB only at `camera.rgb.before_policy`; depth,
  calibration and robot state are unchanged.
- `language_paraphrase`: replaces the task-context language before the Worker
  sees it.
- `action_delay`: delays the host action acknowledgement and can hold the last
  action for a pre-registered number of calls.
- `clean`: records an untouched paired reference.

The proxy never exposes `condition_id` through the wrapped API. The condition
configuration and event log stay in the host-side recorder. It does not score
an episode and does not import `done()` or an official RoboRSIBench result.
`proprio_dropout`, `environment_intervention`, and `ood_unseen_object` remain
explicitly rejected until their host hooks can be implemented without
fabricating state or violating the exposure contract.

## Host integration

```python
from aspire_host_condition_proxy import ConditionConfig, wrap_api

config = ConditionConfig(
    condition_id="vision_occlusion",
    seed=0,
    paired_clean_id="aspire-transfer-supermarket-B1-seed0-clean",
)
wrapped_api, recorder = wrap_api(api, config, receipt_dir=run_dir / "vla_diag")
# Pass wrapped_api to the Worker/runtime boundary, not the original api.
# After the run:
receipt_path, events_path = recorder.write(run_dir / "vla_diag")
```

The final run still has to pass the ASPIRE operational bridge, independent
physical checker, strict/strict20/relaxed/weak labels and CPU/no-render replay.

## Smoke tests

```powershell
python -m unittest discover `
  -s experiments/shared/codex-083-rua-aspire-host-condition-proxy `
  -p "test_*.py" -v
```

Generate a score-free receipt without a simulator:

```powershell
python experiments/shared/codex-083-rua-aspire-host-condition-proxy/aspire_host_condition_proxy.py `
  --out-dir artifacts/rua/codex-083/smoke `
  --condition-id vision_occlusion --seed 0 `
  --paired-clean-id aspire-transfer-supermarket-B1-seed0-clean
```
