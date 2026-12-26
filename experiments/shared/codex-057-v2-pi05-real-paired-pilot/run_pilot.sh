#!/usr/bin/env bash
# Reproducible Codex 057 pipeline.  It is fail-closed and keeps the six-row
# paired denominator from Codex 054 unchanged.
set -euo pipefail

ROOT="${ROOT:?set ROOT to the LIBERO-MOR checkout}"
CHECKPOINT="${CHECKPOINT:?set CHECKPOINT to the complete pi05_libero directory}"
OPENPI_REPO="${OPENPI_REPO:?set OPENPI_REPO to the OpenPI checkout}"
OPENPI_PYTHON="${OPENPI_PYTHON:?set OPENPI_PYTHON to the evaluation Python}"
LIBERO_ROOT="${LIBERO_ROOT:-$ROOT/libero/libero}"
CUDA_DEVICE="${CUDA_DEVICE:-0}"
RESULTS="${RESULTS:-$ROOT/results/codex057_pi05_paired.jsonl}"
TRACE_ROOT="${TRACE_ROOT:-$ROOT/traces/codex057_pi05}"
PROVENANCE="${PROVENANCE:-$ROOT/results/codex057_pi05_checkpoint_provenance.json}"
REPLAY="${REPLAY:-$ROOT/results/codex057_pi05_cpu_replay.json}"
AGGREGATION="${AGGREGATION:-$ROOT/results/codex057_pi05_aggregation.json}"
PARTIAL="${CHECKPOINT}.partial"

if [[ -e "$PARTIAL" || ! -d "$CHECKPOINT" ]]; then
  echo "checkpoint is incomplete: $CHECKPOINT" >&2
  exit 2
fi
for required in params/manifest.ocdbt params/_METADATA params/_sharding; do
  test -f "$CHECKPOINT/$required" || { echo "missing checkpoint file: $required" >&2; exit 2; }
done
for output in "$PROVENANCE" "$RESULTS" "$REPLAY" "$AGGREGATION"; do
  if [[ -e "$output" ]]; then
    echo "refusing to overwrite existing artifact: $output" >&2
    exit 3
  fi
done

mkdir -p "$(dirname "$RESULTS")" "$TRACE_ROOT" "$(dirname "$PROVENANCE")"

"$OPENPI_PYTHON" "$ROOT/experiments/shared/codex-057-v2-pi05-real-paired-pilot/record_provenance.py" \
  --checkpoint "$CHECKPOINT" \
  --openpi-repo "$OPENPI_REPO" \
  --config-name pi05_libero \
  --out "$PROVENANCE"

export CUDA_VISIBLE_DEVICES="$CUDA_DEVICE"
export PYTHONPATH="$ROOT:$OPENPI_REPO/src:$OPENPI_REPO/packages/openpi-client/src:${PYTHONPATH:-}"
export LIBERO_CONFIG_PATH="${LIBERO_CONFIG_PATH:-$HOME/.libero}"
export MUJOCO_GL="${MUJOCO_GL:-egl}"
export OPENPI_DATA_HOME="${OPENPI_DATA_HOME:?set OPENPI_DATA_HOME}"

"$OPENPI_PYTHON" "$ROOT/scripts/evaluate_vla.py" \
  --manifest "$ROOT/experiments/shared/vla-diag-v2-robustness/manifest_v2_core.json" \
  --subset-spec "$ROOT/experiments/shared/codex-054-v2-paired-pilot-current-manifest/subset.json" \
  --policy pi05 \
  --policy-name pi05-codex057-real-jax \
  --condition paired \
  --max-episodes 5 \
  --modalities vision,language,proprioception,action,environment \
  --checkpoint "$CHECKPOINT" \
  --policy-kwargs '{"repo_path":"'"$OPENPI_REPO"'","config_name":"pi05_libero","device":"cuda:0"}' \
  --output "$RESULTS" \
  --diagnostic-dir "$TRACE_ROOT" \
  --camera-height 256 \
  --camera-width 256 \
  --render-gpu-device-id 0

export CUDA_VISIBLE_DEVICES=""
export MUJOCO_GL=disable
export PYTHONPATH="$ROOT:${PYTHONPATH:-}"
"$OPENPI_PYTHON" "$ROOT/experiments/shared/codex-039-pi05-openpi-compat/replay_cpu.py" \
  --manifest "$ROOT/experiments/shared/codex-054-v2-paired-pilot-current-manifest/subset.json" \
  --results "$RESULTS" \
  --trace-root "$TRACE_ROOT" \
  --libero-root "$LIBERO_ROOT" \
  --out "$REPLAY"

"$OPENPI_PYTHON" "$ROOT/experiments/shared/codex-057-v2-pi05-real-paired-pilot/aggregate_paired.py" \
  --results "$RESULTS" \
  --subset "$ROOT/experiments/shared/codex-054-v2-paired-pilot-current-manifest/subset.json" \
  --replay "$REPLAY" \
  --out "$AGGREGATION"

echo "Codex 057 pipeline passed: $AGGREGATION"
