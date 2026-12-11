# Model integration

## Policy contract

The evaluator calls:

```python
class VLAPolicy:
    def reset(self):
        """Clear history and action queues at every episode boundary."""

    def predict(self, observation, language_instruction, robot_state):
        """Return a finite float32 array with shape (7,) in LIBERO action units."""
```

`observation` contains policy-visible camera arrays and environment fields;
`robot_state` contains the policy-visible proprioceptive fields. Policies must
consume these supplied values, including missing/noisy state, rather than
reading hidden simulator state. `language_instruction` is the TaskVariant's
instruction. The evaluator applies actuator perturbations after prediction.
LIBERO uses six normalized delta-pose coordinates and a gripper command
(-1 open, +1 close). Upstream normalization, quaternion/Euler conversion,
camera orientation and gripper conventions belong in the adapter.

Mock and random policies are integration tools only. Check a real policy on
several clean episodes with the normal suite horizons before running the full
benchmark. The presence of an adapter does not establish checkpoint quality.

## Native adapters

Install the upstream project's inference dependencies in an appropriate
environment; weights and upstream source are not bundled. Source paths are
explicit `repo_path` kwargs or the environment variables below; the last
fallback is `third_party/<project>` under this repository.

| Evaluator policy ID | Upstream source | Source-path variable |
| --- | --- | --- |
| `openvla` | https://github.com/openvla/openvla | Install upstream inference dependencies |
| `openvla_oft` | https://github.com/moojink/openvla-oft | `OPENVLA_OFT_ROOT` |
| `pi05`, `pi0` | https://github.com/Physical-Intelligence/openpi | `OPENPI_ROOT` |
| `univla` | https://github.com/OpenDriveLab/UniVLA | `UNIVLA_ROOT` |
| `groot_n1` | https://github.com/NVIDIA/Isaac-GR00T | `GROOT_ROOT` |
| `cogact` | https://github.com/microsoft/CogACT | `COGACT_ROOT` |
| `cogact` (Dexbotic checkpoint) | Dexbotic framework matching the checkpoint | Explicit `repo_path`, default `third_party/dexbotic` |
| `octo` | https://github.com/octo-models/octo | `OCTO_ROOT` |

Example OpenVLA-OFT clean smoke (replace paths and normalization key with the
ones supplied by the checkpoint):

```bash
export OPENVLA_OFT_ROOT=/path/to/openvla-oft
python scripts/run_headless.py --backend auto --gpu 0 \
  --python "$(command -v python)" -- scripts/evaluate_vla.py \
  --policy openvla_oft --checkpoint /path/to/oft-libero-checkpoint \
  --policy-kwargs '{"device":"cuda:0","unnorm_key":"libero_spatial_no_noops"}' \
  --condition clean --suites libero_spatial --max-episodes 5 \
  --output results/oft_clean_smoke.jsonl
```

For π0.5 use `--policy pi05 --checkpoint /path/to/checkpoint
--policy-kwargs '{"repo_path":"/path/to/openpi","config_name":"pi05_libero"}'`.
For UniVLA provide `repo_path`, `suite` and the corresponding suite checkpoint.
For the evaluated Dexbotic CogACT format use `--policy cogact` with kwargs
`{"repo_path":"/path/to/dexbotic","replan_steps":16,"gripper_mode":"native"}`.
The adapter recognizes `model_type: dexbotic_cogact` in the checkpoint config.
The older CogACT backend optionally accepts `COGACT_SITE_PACKAGES` and
`COGACT_LLAMA_BASE`; omit the former when dependencies are installed normally.

π0 and base Octo adapters are available for development but are not part of
the seven-model paper evaluation. Do not substitute these for a named paper
checkpoint. Keep checkpoints' action/state dimensions and normalization
statistics explicit; a generic model checkpoint is not automatically
LIBERO-compatible.

## AVA-VLA, TBD-VLA and isolated Octo

These model stacks can run in child processes while the simulator stays in
its own environment. The private socket bridge supports NumPy arrays across
different Python/NumPy environments and resets the worker's RNG per episode.
Install each checkpoint's upstream repository and pinned dependencies first.

| Factory | Interpreter variable | Upstream source / other assets |
| --- | --- | --- |
| `benchmark_plugins.factories:ava_policy` | `AVA_VLA_PYTHON` | `AVA_VLA_ROOT`; optional `AVA_VLA_TRANSFORMERS_ROOT` points to the required Transformers fork |
| `benchmark_plugins.factories:tbd_policy` | `TBD_VLA_PYTHON` | `TBD_LEROBOT_ROOT`; `TBD_BACKBONE_ASSETS` contains Qwen3-VL config/tokenizer assets |
| `benchmark_plugins.factories:octo_libero_policy` | `OCTO_PYTHON` | `OCTO_ROOT`; checkpoint's `dataset_statistics.json` |
| `benchmark_plugins.factories:octo_base_policy` | `OCTO_PYTHON` | `OCTO_ROOT`; explicit OXE action-statistics key |

Every factory also accepts an explicit `python` and `repo_path` kwarg. The
default interpreter is the evaluator's Python. Configure CUDA libraries inside
the model environment instead of copying another server's library paths.
Factory workers default to offline checkpoint loading; prepare backbone and
tokenizer files beforehand. No source or weight downloads occur implicitly
in these factories.

Example AVA-VLA paired smoke:

```bash
export AVA_VLA_PYTHON=/path/to/ava-env/bin/python
export AVA_VLA_ROOT=/path/to/AVA-VLA
export AVA_VLA_TRANSFORMERS_ROOT=/path/to/transformers-avavla
python scripts/run_headless.py --backend auto --gpu 0 \
  --python "$(command -v python)" -- scripts/evaluate_vla.py \
  --policy external --policy-name AVA-VLA \
  --policy-target benchmark_plugins.factories:ava_policy \
  --checkpoint /path/to/ava-libero-checkpoint \
  --policy-kwargs '{"suite":"libero_spatial","device":"cuda:0"}' \
  --suites libero_spatial --condition paired --max-episodes 5 \
  --output results/ava_smoke.jsonl
```

The AVA adapter explicitly checks for its modified attention implementation.
The TBD adapter strictly restores the saved seven-dimensional action policy
and saved processors. Do not bypass these checks to force an incompatible
model to run. Octo factories accept `statistics_path`, `statistics_key` and
`step`; use the values appropriate for the checkpoint.

## GR00T server mode

Install the GR00T-N1.7 LIBERO inference stack, including its required vision
backbone. Run `scripts/serve_groot_benchmark.py --model-path /path/to/suite
--device cuda:0 --port 5555` in that environment. It serves the official
policy and acknowledges deterministic per-episode RNG reset.

Install `msgpack`, `msgpack-numpy` and `pyzmq` in the evaluator environment.
Use `--policy groot_n1 --checkpoint /path/to/checkpoints` with kwargs
`{"suite":"libero_spatial","server_host":"127.0.0.1","server_port":5555,
"num_open_loop_steps":8}`. The server must load the matching suite checkpoint;
run separate suite jobs/servers as needed. Keep the server on localhost.

## Custom policies and preflight

Use `--policy external --policy-target my_package:make_policy --checkpoint
/path/to/checkpoint --policy-kwargs '{...}'`. The factory receives
`checkpoint_path` and the configured kwargs and returns the three-argument
policy above. No manifest or environment modification is needed.

`python scripts/model_registry.py` produces static compatibility information;
`python scripts/evaluate_multimodel.py` writes a bounded multi-model plan
without loading weights. Native registry entries represent model families;
external AVA/TBD factories use the same evaluator/result contract. The
registry's reported nominal inference frequencies are adapter metadata;
they do not change the environment's 20 Hz control rate.
