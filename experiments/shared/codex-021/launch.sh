#!/usr/bin/env bash
# Run from the frozen checkout after activating the simulator, with the 020 log
# and copies of the 018/020 public JSONs and 011 oracle-0-0-drop.json in phase21.
set -eu
here=experiments/shared/codex-021
export PI_GATE="${PI_GATE:-$PWD/phase21/pi05_gate_5090.json}"
export PI_ASSETS="${PI_ROOT:?}/assets" OPENPI_DATA_HOME="$PI_ROOT/cache/openpi"
export PI_PYTHON="$PI_ROOT/venv/bin/python" PI_MODULES="${PI_MODULES:?}"
export CUDA_VISIBLE_DEVICES="${GPU:?}" MUJOCO_EGL_DEVICE_ID="$GPU"
for cell in "$@"; do
    python3 "$here/run21.py" phase21 "$cell"
done
