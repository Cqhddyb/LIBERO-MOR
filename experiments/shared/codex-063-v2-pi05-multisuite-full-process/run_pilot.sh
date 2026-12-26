#!/usr/bin/env bash
set -euo pipefail
ROOT="${ROOT:?set ROOT to the LIBERO-MOR checkout}"
CHECKPOINT="${CHECKPOINT:?set CHECKPOINT to the complete pi05_libero directory}"
OPENPI_REPO="${OPENPI_REPO:?set OPENPI_REPO to the OpenPI checkout}"
OPENPI_PYTHON="${OPENPI_PYTHON:?set OPENPI_PYTHON to the evaluation Python}"
OPENPI_DATA_HOME="${OPENPI_DATA_HOME:?set OPENPI_DATA_HOME to OpenPI data root}"
LEROBOT_ROOT="${LEROBOT_ROOT:-}"
CUDA_DEVICE="${CUDA_DEVICE:-0}"
BASE="${BASE:-/data/chenqihang/vla-diag-work}"
RESULTS="${RESULTS:-$BASE/results/codex063_pi05_multisuite_full_process.jsonl}"
TRACE_ROOT="${TRACE_ROOT:-$BASE/traces/codex063_pi05_multisuite_full_process}"
PROVENANCE="${PROVENANCE:-$BASE/results/codex063_pi05_multisuite_full_process_checkpoint_provenance.json}"
REPLAY="${REPLAY:-$BASE/results/codex063_pi05_multisuite_full_process_cpu_replay.json}"
AGGREGATION="${AGGREGATION:-$BASE/results/codex063_pi05_multisuite_full_process_aggregation.json}"
SUBSET="$ROOT/experiments/shared/codex-063-v2-pi05-multisuite-full-process/subset.json"
LIBERO_ROOT="${LIBERO_ROOT:-$ROOT/libero/libero}"
PARTIAL="${CHECKPOINT}.partial"

if [[ -n "$LEROBOT_ROOT" && ! -d "$LEROBOT_ROOT/lerobot" ]]; then
  echo "LEROBOT_ROOT must contain the lerobot package: $LEROBOT_ROOT" >&2
  exit 2
fi

if [[ -e "$PARTIAL" || ! -d "$CHECKPOINT" ]]; then echo "checkpoint incomplete" >&2; exit 2; fi
for required in params/manifest.ocdbt params/_METADATA params/_sharding; do test -f "$CHECKPOINT/$required" || { echo "missing $required" >&2; exit 2; }; done
for output in "$PROVENANCE" "$RESULTS" "$REPLAY" "$AGGREGATION"; do if [[ -e "$output" ]]; then echo "refusing to overwrite $output" >&2; exit 3; fi; done
mkdir -p "$(dirname "$RESULTS")" "$TRACE_ROOT" "$(dirname "$PROVENANCE")"
"$OPENPI_PYTHON" "$ROOT/experiments/shared/codex-057-v2-pi05-real-paired-pilot/record_provenance.py" --checkpoint "$CHECKPOINT" --openpi-repo "$OPENPI_REPO" --config-name pi05_libero --out "$PROVENANCE"
export CUDA_VISIBLE_DEVICES="$CUDA_DEVICE"
export PYTHONPATH="$ROOT:$OPENPI_REPO/src:$OPENPI_REPO/packages/openpi-client/src${LEROBOT_ROOT:+:$LEROBOT_ROOT}:${PYTHONPATH:-}"
export LIBERO_CONFIG_PATH="${LIBERO_CONFIG_PATH:-$HOME/.libero}"
export MUJOCO_GL="${MUJOCO_GL:-egl}"
export OPENPI_DATA_HOME
"$OPENPI_PYTHON" "$ROOT/scripts/evaluate_vla.py" --manifest "$ROOT/experiments/shared/vla-diag-v2-robustness/manifest_v2_core.json" --subset-spec "$SUBSET" --policy pi05 --policy-name pi05-codex063-real-jax --condition paired --max-episodes 20 --modalities vision,language,proprioception,action,environment --checkpoint "$CHECKPOINT" --policy-kwargs '{"repo_path":"'"$OPENPI_REPO"'","config_name":"pi05_libero","device":"cuda:0"}' --output "$RESULTS" --diagnostic-dir "$TRACE_ROOT" --camera-height 256 --camera-width 256 --render-gpu-device-id 0
export CUDA_VISIBLE_DEVICES=""
export MUJOCO_GL=disable
export PYTHONPATH="$ROOT:${PYTHONPATH:-}"
"$OPENPI_PYTHON" "$ROOT/experiments/shared/codex-039-pi05-openpi-compat/replay_cpu.py" --manifest "$SUBSET" --source-manifest "$ROOT/experiments/shared/vla-diag-v2-robustness/manifest_v2_core.json" --results "$RESULTS" --trace-root "$TRACE_ROOT" --libero-root "$LIBERO_ROOT" --out "$REPLAY"
"$OPENPI_PYTHON" "$ROOT/experiments/shared/codex-063-v2-pi05-multisuite-full-process/aggregate_full_process.py" --results "$RESULTS" --subset "$SUBSET" --replay "$REPLAY" --out "$AGGREGATION"
echo "Codex 063 passed: $AGGREGATION"
