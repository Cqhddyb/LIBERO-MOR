#!/usr/bin/env bash
# Run a single disjoint shard. Output roots for previously launched suites are never reused.
set -euo pipefail
: "${BASE:?set BASE to the provisioned runtime root}" "${OUT:?set OUT to a new experiment path}" "${GPU:?set GPU to a free physical index}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "$here/../../.." && pwd)"
case "$1" in libero_spatial|libero_goal|libero_10|libero_object) ;; *) exit 2;; esac
[[ "$GPU" =~ ^[0-9]+$ ]] || exit 3
extra=()
if [[ ${2:-} == --resume ]]; then
    extra=(--resume)
else
    [[ ! -e "$OUT/$1" ]] || exit 3
fi
export PYTHONFAULTHANDLER=1
free=$(nvidia-smi -i "$GPU" --query-gpu=memory.free --format=csv,noheader,nounits)
used=$(nvidia-smi -i "$GPU" --query-gpu=memory.used --format=csv,noheader,nounits)
((free >= 32000 && used < 500)) || { echo 'requested GPU busy'; exit 4; }
export PYTHONPATH="$root:$BASE/sim6_real:$BASE/openpi/src:$BASE/openpi/packages/openpi-client/src:$BASE/lerobot-0cf8648"
export LD_LIBRARY_PATH="$BASE/egl_lib:/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export OPENPI_DATA_HOME="$BASE/openpi-data" MUJOCO_GL=egl CUDA_VISIBLE_DEVICES="$GPU" MUJOCO_EGL_DEVICE_ID="$GPU"
export XLA_PYTHON_CLIENT_PREALLOCATE=false OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export LIBERO_CONFIG_PATH="${LIBERO_CONFIG_PATH:-$HOME/.libero}"
cd "$root"
exec "$BASE/pi05-venv2/bin/python" -u "$here/fixed_rollout.py" --suite "$1" --openpi "$BASE/openpi" \
  --checkpoint "$OPENPI_DATA_HOME/openpi-assets/checkpoints/pi05_libero" --output "$OUT" "${extra[@]}"
