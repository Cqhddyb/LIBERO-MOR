# Installation and headless execution

Python 3.10 is the simulator reference runtime. Install the lightweight package
with `pip install -e '.[analysis,test]'`. Install PyTorch for your CUDA/driver
combination separately, then `pip install -r requirements-sim.txt` for rollouts.
The reference simulator uses robosuite 1.4.1 and MuJoCo 3.4.0. Do not replace
robosuite with 1.5 without validating controller and action compatibility.

The code namespace is `libero`; remove competing editable LIBERO installs from
the evaluation environment. Run the documented scripts from the repository
root. Model frameworks have conflicting Torch/JAX/Transformers dependencies;
install those in separate environments when needed.

## Assets and configuration

Download the asset archive from
https://huggingface.co/datasets/Sylvest/LIBERO-plus/tree/main and extract its
`assets` directory into `libero/libero/`. These multi-GB assets are deliberately
outside Git. Expected subdirectories include `scenes`, `textures`,
`articulated_objects`, `stable_hope_objects`, `stable_scanned_objects`,
`turbosquid_objects`, and `new_objects`.

Alternatively, `configure_libero.py --assets /absolute/path/to/assets` creates
a local symlink. This matters because some inherited object loaders resolve
paths relative to the package, independently of LIBERO's YAML configuration.
The command refuses to replace an existing different asset directory or a
different configuration.

Before importing LIBERO:

```bash
export LIBERO_CONFIG_PATH="$PWD/.cache/libero"
export MPLCONFIGDIR="$PWD/.cache/matplotlib"
export TMPDIR="$PWD/.tmp"
mkdir -p "$TMPDIR"
python scripts/configure_libero.py --check-assets
```

The 40 BDDL files and 40 paired initial-state files are included; demonstration
datasets are unnecessary for evaluation. Saved initial states use the
upstream PyTorch serialization format.

## No monitor required

Use `scripts/run_headless.py --backend auto --gpu 0 --python /env/bin/python --
scripts/evaluate_vla.py ...`. It preflights rendering and selects NVIDIA EGL,
with an Xvfb/GLFW fallback when available. Xvfb and system OpenGL libraries must
be installed by the host administrator if the EGL driver is unavailable.

`--gpu` selects the physical EGL device; it does not itself set
`CUDA_VISIBLE_DEVICES`. Set CUDA visibility explicitly for policy inference,
for example `CUDA_VISIBLE_DEVICES=0 python scripts/run_headless.py --gpu 0 ...`.
With one CUDA-visible GPU, model kwargs should use `"device":"cuda:0"`,
regardless of the physical index. The benchmark controller runs at 20 Hz.

For a manually configured EGL runtime:

```bash
NUMBA_DISABLE_JIT=1 MUJOCO_GL=egl PYOPENGL_PLATFORM=egl \
  python scripts/evaluate_vla.py --policy mock --max-episodes 1 --max-steps 10
```

The legacy LIBERO-Plus ImageMagick blur path is optional; the MOR sensor
perturbations use OpenCV/Pillow. Diagnostic errors and dependency failures
must be resolved before reporting a policy's benchmark success rate.
