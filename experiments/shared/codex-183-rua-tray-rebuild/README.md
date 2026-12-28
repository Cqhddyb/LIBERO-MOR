# Rebuild the kitchen and study hand-backs

[Registration](../2026-12-28-codex-183-rua-tray-rebuild.md) · [Builder](../../../scripts/vla_diag_rua_tray_rebuild.py) · [Pilot](pilot.json) · [Prefix receipts](complete.json) · [Worker checks](checks.json) · [Held-object benchmark](../codex-181-rua-tray-held-object/README.md)

The held-object test needs real camera images. A public transcript alone is not enough to run another model. This builder regenerates the inputs from standard assets and the checked-in tools. It does **not** need saved frames, actions, position estimates, planner weights or an API key. It stops after the second hand-back at tick 240, before any answer to the test question could influence the state.

In a new evaluator directory on the same software stack, **36/36 hand-backs** matched. Initial observations at ten starts drove 20 isolated vision-tool calls. The 36 prefixes covered 8,640 simulation ticks, 72 returns of authority and 216 camera reads at ticks 0, 140 and 240. All 108 original request packets and their public representations matched. At the final hand-back, 36 image pairs generated 216 distinct RGB questions. They matched **432/432** earlier model input receipts byte for byte, without querying either model. The six gray questions per worker are separate. This is a test of clean regeneration with the specified renderer, not portability to other renderers. It adds no new policy successes.

## Recount the public receipts

From the repository root, with Python 3.10+, NumPy and Pillow:

```sh
D=experiments/shared/codex-183-rua-tray-rebuild
python "$D/check183.py"
python -m unittest discover -s "$D"
```

This checks source bindings and counts, not the original pixels. Use the following steps to check pixels and run your own planner.

## Rebuild in a fresh directory

Use Linux with the [pinned assets](../codex-110-atlas-four-workspaces/assets.json) under `libero/libero/assets` and the [software-rendering prerequisites](../codex-139-rua-clean-rebuild/README.md). A different renderer may not be byte-compatible. A mismatch is a failed reproduction, not a reason to replace the committed reference. Use a fresh directory outside the repository. Do not point a policy at this directory.

```sh
set -eu
D=experiments/shared/codex-183-rua-tray-rebuild
BUILD=scripts/vla_diag_rua_tray_rebuild.py
CLI=scripts/vla_diag_rua_held.py
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
export CUDA_VISIBLE_DEVICES='' MUJOCO_GL=egl PYOPENGL_PLATFORM=egl
export LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe LP_NUM_THREADS=1
export __EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/50_mesa.json
export MESA_SHADER_CACHE_DISABLE=true OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
unset MUJOCO_EGL_DEVICE_ID
WORK=$(mktemp -d)
echo "Private working directory: $WORK"
python "$BUILD" pilot "$WORK/bank"
```

The pilot must contain the two different packages above the kitchen plate. Check the digest for `pilot 2` against `f92c12883d6713a1b4c7518a22dae519ccf2b80d4647248b5bea0ab0784840d6` (LF bytes). Keep the same shell:

```sh
PIN=$(sha256sum "$WORK/bank/pilot.json" | cut -d' ' -f1)
test "$PIN" = f92c12883d6713a1b4c7518a22dae519ccf2b80d4647248b5bea0ab0784840d6
python "$BUILD" finish "$WORK/bank" --pin "$PIN"
python "$BUILD" verify "$WORK/bank"
PACKETS="$WORK/bank/packets"
python "$D/check183.py" --packets "$PACKETS"
python experiments/shared/codex-181-rua-tray-held-object/card181.py --packets "$PACKETS"
```

`finish` validates the first pair and generates the other 34 prefixes. It does not overwrite files, repeat the pilot or resume uncertain attempts. `verify` checks local files, including the camera packets and both sets of tool predictions; it does not reset the simulator. The optional `--packets` checks bind the actual RGB bytes to the earlier decision requests without calling a policy.

## Test a new worker

```sh
python "$CLI" --tray run "$PACKETS" "$WORK/example" --worker python -I -u experiments/shared/codex-164-rua-intent-format/example164.py
python "$CLI" --tray verify "$PACKETS" "$WORK/example"
python "$CLI" --tray score "$WORK/example/answers.json" "$WORK/rescored.json"
```

The example chooses A. Replace it with a trusted, stateless JSONL worker and choose a new output path. Provide only the two visible fields (`text`, `rgb`) over the worker pipe. The host uses RGB-D and a calibrated servo for reconstruction; the worker sees only front and wrist RGB plus the question. This is a **supplied-state decision test**, not a blind server or a test of fully autonomous collection.
