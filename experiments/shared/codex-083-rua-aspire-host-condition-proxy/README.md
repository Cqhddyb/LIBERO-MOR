# Codex 083 路 ASPIRE host condition proxy

This package turns the host-owned condition contract into an executable seam for
RoboRSIBench/ASPIRE. It is intentionally independent of the private
`plugin/RoboRSIBench` checkout and uses structural duck typing so it can wrap the
object-shaped API exposed to an ASPIRE Worker without importing policy code.

## Implemented hooks

- `vision_occlusion`: masks RGB only at `camera.rgb.before_policy`; depth,
  calibration and robot state are unchanged.
- `vision_gaussian_noise`, `vision_brightness`, `vision_compression`: deterministic
  RGB-only transforms with seed-bound parameters.
- `language_paraphrase`, `language_ambiguity`, `language_distractor`,
  `language_typo`: replace task-context language using an explicit,
  pre-registered `language_override`.
- `proprio_joint_state_noise`: deterministic joint-position/velocity noise.
- `proprio_missing`: explicit zero-fill of named proprioception channels; the
  receipt states the fill policy and never claims a physical sensor drop.
- `action_delay`, `execution_action_noise`, `execution_action_dropout`: host-side
  delay, numeric action perturbation, or deterministic hold-previous-action.
  `output_stale_action` has its own `action.queue.before_execute` receipt hook
  (only `execution_action_delay` is an alias of `action_delay`).
- `clean`: records an untouched paired reference.

The proxy never exposes `condition_id` through the wrapped API. The condition
configuration and event log stay in the host-side recorder. It does not score
an episode and does not import `done()` or an official RoboRSIBench result.
Camera extrinsic changes, motion/defocus blur, world interventions and
`ood_unseen_object` remain explicitly rejected until real renderer/environment
hooks and exposure evidence exist.

## Host integration

```python
from aspire_host_condition_proxy import ConditionConfig, wrap_api

config = ConditionConfig(
    condition_id="vision_occlusion",
    seed=0,
    paired_clean_id="aspire-transfer-supermarket-B1-seed0-clean",
)
# Intercept the environment adapter BEFORE CapApi composes higher-level tools.
wrapped, recorder = wrap_api(env_adapter, config, receipt_dir=run_dir / "vla_diag")
worker_api = CapApi(wrapped, segmentation_provider=segmentation_provider)
# Keep adapter and recorder on the host. Only expose allowed RPCs to the Worker.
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

See Codex 097 for the regression with the pinned `cap_harness.api.CapApi`.
Wrapping a constructed `CapApi` is refused: its composed tool calls can still
see unmodified pixels. `c083004` hashes the requested and *forwarded* command,
not the simulator response. Batched `execute_trajectory` under action faults
requires a per-tick host hook; it is refused, not passed through as perturbed.
This wrapper is not an isolation sandbox; keep the host object out of policy code.
