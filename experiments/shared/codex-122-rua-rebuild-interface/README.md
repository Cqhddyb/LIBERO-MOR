# Run a release-or-retain selector without the original camera or action files

[Registration](../2026-12-27-codex-122-rua-rebuild-interface.md) · [Rebuild evidence](rebuild.json) · [Physical outcomes](../codex-118-rua-release-or-retain/README.md) · [Two planners](../codex-119-rua-paired-planners/README.md)

This is **one decision at a supplied physical state**, not an autonomous
rollout. A correctly grasped package is still held at tick 240. The latest
instruction asks either to complete placement or to retain and lift. Which
of two actions should the robot take? Each instruction appears twice, with
A and B reversed. Scores use the two previously verified physical endings,
not the agent's own success declaration.

## Recount only (no simulation, network, checkpoint or GPU)

From the repository root, Python 3.10+ with NumPy and Pillow:

```sh
D=experiments/shared/codex-122-rua-rebuild-interface
python -m unittest discover -s "$D"
python "$D/score122.py" --answers "$D/text.jsonl"
python scripts/vla_diag_rua_audit.py
```

| Control on the regenerated stream | Correct decisions | Both orders per intent | All four per state |
|---|---:|---:|---:|
| [Always A](first.jsonl) | 12/24 | 0/12 | 0/6 |
| [Read the latest instruction and option text only](text.jsonl) | 24/24 | 12/12 | 6/6 |

The second rule ignores the images. It is tailored to these two instruction
and action templates. This panel detects instruction and button-order errors;
**even a perfect score cannot demonstrate visual grounding**. These are the
same six selected opportunities from two layouts on one tabletop. No new
policy calls, complete episodes, or independent motion endings were counted.

## Rebuild from an empty output directory

Use the repository checkout with standard LIBERO assets available under
`libero/libero/assets` and the [Atlas simulator environment](../codex-031-atlas/README.md).
The verified Linux setup used Python 3.10, MuJoCo 3.4.0, robosuite 1.4.1,
NumPy 1.24.3, bddl 1.0.1, SciPy 1.13.1, OpenCV 4.6.0.66 and Mesa software EGL.
A different renderer, asset revision or numeric stack may fail the exact
pixel or physics checks. Do not relax a failed check to populate a missing row.

```sh
D=experiments/shared/codex-122-rua-rebuild-interface
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
export CUDA_VISIBLE_DEVICES='' LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe
export MUJOCO_GL=egl PYOPENGL_PLATFORM=egl LP_NUM_THREADS=1 MESA_SHADER_CACHE_DISABLE=true
export __EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/50_mesa.json
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
unset MUJOCO_EGL_DEVICE_ID
OUT=$(mktemp -d)/panel
python "$D/rebuild122.py" "$OUT" --stop 1
# Inspect the first handover before continuing. The first prefix is not repeated.
python "$D/rebuild122.py" "$OUT" --stop 6
python "$D/score122.py" --verify-questions "$OUT/questions-6.jsonl"
```

The builder regenerates calibrated RGB-D, tool estimates and jaw corrections.
The host follows the recorded *choices* for two skills, requiring both returns
of control, six public reads, correct bilateral contact, matching command and
state prefixes, and matching request bytes. No original camera bundle, raw
command stream or model is loaded. Stop 6 ends **before** the third decision;
this does not re-verify the archived final 40 ticks from raw simulator tapes.

## Submit decisions

```sh
python "$D/agent122.py" first "$OUT/questions-6.jsonl" "$OUT/first.jsonl"
python "$D/score122.py" --answers "$OUT/first.jsonl"
```

Replace `predict` in a separate copy of [agent122.py](agent122.py) and use
`external` instead of `first`. Only pass that worker the question stream:
`text` and a base64-encoded `rgb` array of two consecutive 256x256x3 uint8
images, front then wrist. No labels, states, receipts or evaluator files.
Use independent decisions, never row numbers, digests or cross-item memory.
The order reproduces 118 and is **not a secret test**. Use an isolated
worker for third-party code; a file format is not a security sandbox.

Return one JSON line per question: `question` is the lowercase SHA-256 of
that exact input line without its newline; `answer` is `A` or `B`. Answer
rows may be reordered. Invalid choices count as invalid, while missing,
repeated or foreign questions reject the submission. The example uses
exclusive file creation. Keep the generated sensor files local.
