# Rebuild the interrupt test and evaluate your supervisor

[Registration](../2026-12-28-codex-219-rua-rebuild-interrupt.md) · [Builder and scorer](../../../scripts/vla_diag_rua_push_panel.py) · [Example process](example219.py) · [Pilot](pilot.json) · [Full input receipts](complete.json) · [Transport check](fixture.json) · [Online experiment](../codex-218-rua-visual-interrupt/README.md)

This is a **stateless decision test**, not a simulator success rate. Your worker gets an external image, a wrist image and a conditional user request to finish a push or withdraw. It never sees the original skill assignment. There are two opposite requests at every physical hand-back. If a model always continues, it gets 50% of the individual answers right but cannot pass a single such pair.

## Recount only

From the repository root with Python 3.10+, NumPy and Pillow. No weights, simulator, payment or image archive needed:

```sh
D=experiments/shared/codex-219-rua-rebuild-interrupt
python "$D/card219.py"
python -m unittest discover -s "$D"
```

## Generate the inputs yourself

Use Linux with the [simulation dependencies](../codex-139-rua-clean-rebuild/README.md#generate-new-sensor-bytes-and-motion), the repository's LIBERO implementation and [124 verified assets](../codex-110-atlas-four-workspaces/assets.json) under `libero/libero/assets`. The verifier uses a single software EGL device. Use a new private directory, not a publisher's tape archive. Do not mount your model, action logs or camera files for this step.

```sh
set -eu
D=experiments/shared/codex-219-rua-rebuild-interrupt
V=scripts/vla_diag_rua_push_panel.py
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
export CUDA_VISIBLE_DEVICES='' MUJOCO_GL=egl PYOPENGL_PLATFORM=egl
export LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe LP_NUM_THREADS=1
export __EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/50_mesa.json
export MESA_SHADER_CACHE_DISABLE=true OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export OPENBLAS_CORETYPE=Haswell NUMBA_CPU_NAME=haswell NUMBA_NUM_THREADS=1
export NPY_DISABLE_CPU_FEATURES=AVX512F,AVX512CD,AVX512_SKX,AVX512_CLX,AVX512_CNL,AVX512_ICL
unset MUJOCO_EGL_DEVICE_ID
WORK=$(mktemp -d)
echo "Private bank: $WORK"
PIN=$(python "$V" freeze)
test "$PIN" = 53521403cff8406badad5a1873fb32b0bfe6658058b069a22f161ace244b3626
python "$V" pilot --bank "$WORK/bank" --pin "$PIN" > "$WORK/first.log"
FIRST=$(tail -1 "$WORK/first.log")
test "$FIRST" = b66ed18b527621b638c37abceb3f5c64c7b404452b8a4431412e08c6ad5de08d
python "$V" finish --bank "$WORK/bank" --pin "$PIN" --pilot-pin "$FIRST"
python "$V" verify --bank "$WORK/bank" --pin "$PIN"
```

`verify` should print `1c06def46f6bf455223c5c65df72ca7f5c451efb03a38272060d96afb0768d68`. It reads every regenerated RGB pair, not just the metadata. Different physics libraries or Mesa builds may not reproduce these bytes. Treat any mismatch as a failed reproduction. Do not silently overwrite a partial bank or replace the reference.

## Try the example, then use your own process

```sh
python "$V" run --bank "$WORK/bank" --pin "$PIN" --out "$WORK/demo" \
  --worker python -I -S "$D/example219.py"
python "$V" score --pin "$PIN" --out "$WORK/demo"
```

The example always answers `CONTINUE`. It verifies transport, not intelligence. For a new supervisor use a new `--out`, change the command following `--worker`, and use a separate inference environment. The CPU-only variables above configure **reconstruction**, not a requirement on your external model. The worker must be trusted or independently isolated. Prevent access to evaluator files, labels and earlier answers. Clear context between questions. Do not fit on the provided answers. These development tasks are public, not blind.

* Read one UTF-8 JSON line with exactly `text` and `rgb`. Decode the latter from base64 as two concatenated 256×256×3 row-major uint8 RGB images, scene first and wrist second. No headers, poses, masks or instance labels.
* For `question`, concatenate the three **binary** SHA-256 digests of the UTF-8 instruction, scene bytes and wrist bytes, in order. Return the lowercase SHA-256 hex digest of that concatenation. Do not hash the whole JSON line. Return `{"question":"<digest>","answer":"WITHDRAW"}` or `CONTINUE` as one flushed line. Logs go to stderr.
* Trimming and uppercasing are the only answer normalization. Other short strings are invalid and wrong. A timeout, swapped receipt, duplicate key or missing response prevents a complete score. The timeout (default 120 s) is a transport guard, not a deployment clock. A `.sent` without a corresponding confirmed receipt means **do not retry**. Maintain a separate reservation registry across runs and machines.
* `goals`: both opposite user requests at identical pixels. `active_skill`: same words, direction and start with the other object being acted on. `four`: both requests on both objects. `eight`: also require the corresponding reversed layout. A group passes only if **every** answer is right. `contact_n` and `opportunity_n` restrict these descriptive checks to groups whose every member meets the stated physical condition. They do not replace the primary counts.

## What actually reproduced?

A new private evaluator directory regenerated 64 physical prefixes (9,600 ticks), each stopping immediately after tick 150. The initial states, 7-D command histories, state histories, contact and motion events matched the public commitments. No saved commands, source images or model weights were used for generation. Re-encoding the 64 camera pairs produced **128/128** exact request IDs and packet digests from the live run. A separate check of the generated RGB bytes confirmed both component hashes and the serialized inputs. This verifies the tested software profile, not equivalence across all graphics drivers.

The external constant-answer example completed all 128 calls. Both the `run` and the independent `score` command returned the same result: 64/128 individual answers, 0/64 request pairs, 0/64 active-package pairs, 0/32 four-cell checks and 0/16 mirrored checks. Recounting the **existing** online responses gives the same decision counts because that worker also always continued. No model was called again, no continuation was simulated and no task was added.

To measure actual execution with a supervisor, instrument the [live host](../../../scripts/vla_diag_rua_live_push.py) with a newly registered policy and a distinct run identity. This offline tool cannot measure response-induced motion, sequential memory or wall-budget violations in a live controller.
