# Rebuild the Tree-40 evaluator without private trajectories

[Registration](../2026-12-27-codex-139-rua-clean-rebuild.md) · [Builder](../../../scripts/vla_diag_rua_rebuild.py) · [Pilot](pilot.json) · [All receipts](complete.json) · [Checks](checks.json)

The clean build regenerated **80/80 physical branches** and their independent
CPU replays from standard assets. It did not read old RGB images, commands,
vision predictions or a model. It checked the resulting command streams,
states, judgments and camera bytes against the public reference. The 320
camera-pair reads reduce to 135 distinct pairs. These reproduce 106 earlier
[model input records](../codex-138-rua-missing-aperture/README.md) across
two models, comprising only 58 different packets. No new agent calls, task
scores or workspaces are counted. This tests a new data directory on the
same compatible software stack, **not portability across renderers**.

## Recount small receipts only

Run in the repository root with Python 3.10+, NumPy and Pillow:

```sh
D=experiments/shared/codex-139-rua-clean-rebuild
python "$D/verify139.py"
python -m unittest discover -s "$D"
```

This verifies the recorded links, not the raw images or a fresh simulation.

## Generate new sensor bytes and motion

Use a Linux environment with the [124 pinned assets](../codex-110-atlas-four-workspaces/assets.json)
under `libero/libero/assets` and the local LIBERO sources. The tested versions
were Python 3.10.22, MuJoCo 3.4.0, robosuite 1.4.1, NumPy 1.24.3, SciPy
1.13.1, OpenCV 4.6.0.66 and BDDL 1.0.1. Use the [software-only EGL device](../../../scripts/vla_diag_atlas_rgbd.py)
with Mesa llvmpipe, not an NVIDIA or other hardware renderer. The two-view
skill runs as a separate process. Work outside the repository with a fresh
location and keep everything there private.

```sh
set -eu
D=experiments/shared/codex-139-rua-clean-rebuild
BUILD=scripts/vla_diag_rua_rebuild.py
TREE=scripts/vla_diag_rua_tree.py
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

Only proceed if the four fresh branches pass and the command prints `PILOT`.
Keep the same shell. Use **your own** pilot file digest, not ours: the file
includes measured tool time. The physical reference digest is fixed.

```sh
PIN=$(sha256sum "$WORK/bank/pilot.json" | cut -d' ' -f1)
python "$BUILD" finish "$WORK/bank" --pin "$PIN" --workers 1
python "$BUILD" verify "$WORK/bank"
python "$TREE" pack "$WORK/bank" "$WORK/tree40.zip"
python "$D/verify139.py" --archive "$WORK/tree40.zip"
```

The final command checks every prior **input packet** against newly generated
pixels. It does not execute either model. ZIP timestamps need not match. Use
`--workers 1` through `4` depending on available CPU and memory. A failed or
partially filled root is not silently resumed; inspect it rather than splicing
in reference files. Never send the host's files or labels to a planner.

For a new agent, follow the [JSONL worker protocol](../codex-136-rua-interactive-tree/README.md).
Only the worker reads the input pipe; it must not have access to the bank.
A deterministic example for a trusted local check:

```sh
python "$TREE" run "$WORK/tree40.zip" "$WORK/example" --worker \
  python -I -u experiments/shared/codex-136-rua-interactive-tree/worker136.py opening
python "$TREE" score "$WORK/example/answers.json" "$WORK/recount.json"
```
