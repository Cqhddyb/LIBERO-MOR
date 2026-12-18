# 021: pi0.5 development quartet

See the [registration and dated amendments](../2026-12-18-codex-021-pi05-core-restart.md).
The 20 zero-arm commands are a **static** release (011), not an in-transport intervention.
This runner accepts task 0, init 0 only. Do not count these four correlated cells in a formal comparison.

## Reproduction

Use a private working copy on Linux and run from the checkout root. Keep assertions enabled.
Required private inputs are the 004 `phase4-reference.npz` in `experiments/shared/codex-004/`,
the 011 `phase11/dev/oracle-0-0-drop.npz`, the audited LIBERO assets, and the 018 OpenPI
conversion, runtime, source archive and tokenizer. The oracle can be regenerated with
`codex-011/recovery.py oracle ... 0:0`; the archived prefix hashes must still match.
In `phase21/` stage the checked-in `oracle-0-0-drop.json` from 011 dev,
`pi05_gate_5090.json` from 018 and `sim_env_gate_5090.json` from 020.

`PI_ROOT` contains `venv/`, `assets/{openpi-215abfb,openpi-215abfb.tar.gz,pi05_libero_official_torch}`
and `cache/openpi/big_vision/paligemma_tokenizer.model`. `PI_MODULES` is the import root of
the 018 `vla_diag_layer3` code. Set `LIBERO_CONFIG_PATH` for the current checkout and activate
the 020 simulation stack with local code first. Pin OpenBLAS and OMP to one thread, disable
Numba JIT, use `CUDA_DEVICE_ORDER=PCI_BUS_ID`, `MUJOCO_GL=egl`, `PYOPENGL_PLATFORM=egl`.
Select an idle card in `GPU`. On each selected device run:

```bash
export CUDA_VISIBLE_DEVICES="$GPU" MUJOCO_EGL_DEVICE_ID="$GPU"
python3 experiments/shared/codex-020/run_gate.py --project "$PWD" --gpu-id "$GPU" > "phase21/gate-$GPU.log"
python3 experiments/shared/codex-021/run21.py phase21 prefix-check
```

For a new device class repeat the 018 gate before proceeding. Use the model interpreter,
not the simulator PYTHONPATH. Check the public identity and config against 018.

```bash
export PI_GATE="$PWD/phase21/pi05-gate-local.json"
PYTHONPATH="$PI_MODULES" OPENPI_DATA_HOME="$PI_ROOT/cache/openpi" "$PI_ROOT/venv/bin/python" \
  experiments/shared/codex-018/run_gate.py --openpi-src "$PI_ROOT/assets/openpi-215abfb" \
  --checkpoint "$PI_ROOT/assets/pi05_libero_official_torch" --output "$PI_GATE"
bash experiments/shared/codex-021/launch.sh original_A original_B swapped_A swapped_B
CUDA_VISIBLE_DEVICES='' python3 experiments/shared/codex-021/replay21.py phase21 --control
CUDA_VISIBLE_DEVICES='' python3 experiments/shared/codex-021/replay21.py phase21
```

The cell names can be split across gated cards of the same class. Each invocation starts
a new interpreter per cell. On interruption, retain the logs and rerun only the missing
cell names. The runner ignores unfinished staging directories and refuses to overwrite a
completed cell. Keep raw archives and gate logs private. The four-cell CPU replay must
finish before publishing `phase21/summary.json`. The separate `control.json` uses no model.

## Reading the scores

- `*_first` counts autonomous steps starting at 1. Add the prefix length (0, 36, 130)
  for total physical time in steps, excluding initialization. Each step takes 50 ms of simulated time.
- `strict_first` and `relaxed_first` are the **ends** of the first qualifying ten-frame windows.
  `strict` and `relaxed` refer to the final ten frames. Only the latter allows basket contact.
- For `strict20`, `relaxed20` and `inside20` divide by `followed`, not `n`. Missing follow-up
  is null. Later losses are conditional on `strict_ever`, including cases that later recover.
- `other_total3` counts at least three frames, `other_run3` at least three consecutive frames.
  Neither measures damage. `source_done` is the original task signal and never terminates a rollout.
- `E4-static` reports the confirmed-release denominator. Grasp and lift there refer only to the
  post-reset suffix. A failed attempt counts; a protocol violation blocks acceptance of the quartet.
