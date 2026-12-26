#!/usr/bin/env bash
# Codex 068 source-selector retry.  This runner never overwrites an artifact
# and admits the extension only after exact CPU/no-render replay.
set -euo pipefail

ROOT="${ROOT:?set ROOT to the clean LIBERO-MOR checkout}"
CHECKPOINT="${CHECKPOINT:?set CHECKPOINT to the complete pi05_libero directory}"
OPENPI_REPO="${OPENPI_REPO:?set OPENPI_REPO to the OpenPI checkout}"
OPENPI_PYTHON="${OPENPI_PYTHON:?set OPENPI_PYTHON to the evaluation Python}"
OPENPI_DATA_HOME="${OPENPI_DATA_HOME:?set OPENPI_DATA_HOME to the OpenPI data root}"
BASE="${BASE:-/data/chenqihang/vla-diag-work}"
LEROBOT_ROOT="${LEROBOT_ROOT:-$BASE/lerobot-0cf8648}"
SIM_SITE_PACKAGES="${SIM_SITE_PACKAGES:-$BASE/sim6_real}"
CUDA_DEVICE="${CUDA_DEVICE:-0}"
POLICY_NAME="${POLICY_NAME:-pi05-codex068-language-paraphrase-r3}"
RESULTS="${RESULTS:-$BASE/results/codex068_pi05_language_paraphrase_retry3.jsonl}"
TRACE_ROOT="${TRACE_ROOT:-$BASE/traces/codex068_pi05_language_paraphrase_retry3}"
PROVENANCE="${PROVENANCE:-$BASE/results/codex068_pi05_language_paraphrase_retry3_checkpoint_provenance.json}"
REPLAY="${REPLAY:-$BASE/results/codex068_pi05_language_paraphrase_retry3_cpu_replay.json}"
AGGREGATION="${AGGREGATION:-$BASE/results/codex068_pi05_language_paraphrase_retry3_aggregation.json}"
SUBSET="$ROOT/experiments/shared/codex-068-v2-pi05-language-paraphrase/subset_pi05_language_paraphrase_v1.json"
SOURCE_MANIFEST="$ROOT/experiments/shared/vla-diag-v2-robustness/manifest_v2_core.json"
LIBERO_ROOT="${LIBERO_ROOT:-$ROOT/libero/libero}"
PARTIAL="${CHECKPOINT}.partial"

if [[ -e "$PARTIAL" || ! -d "$CHECKPOINT" ]]; then
  echo "checkpoint incomplete: $CHECKPOINT" >&2
  exit 2
fi
for required in params/manifest.ocdbt params/_METADATA params/_sharding; do
  test -f "$CHECKPOINT/$required" || { echo "missing checkpoint file: $required" >&2; exit 2; }
done
if [[ ! -d "$LEROBOT_ROOT/lerobot" ]]; then
  echo "LEROBOT_ROOT must contain lerobot/: $LEROBOT_ROOT" >&2
  exit 2
fi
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
export PYTHONPATH="$ROOT:$SIM_SITE_PACKAGES:$OPENPI_REPO/src:$OPENPI_REPO/packages/openpi-client/src:$LEROBOT_ROOT${PYTHONPATH:+:$PYTHONPATH}"
export LIBERO_CONFIG_PATH="${LIBERO_CONFIG_PATH:-$HOME/.libero}"
export MUJOCO_GL="${MUJOCO_GL:-egl}"
export LD_LIBRARY_PATH="$BASE/egl_lib:/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export OPENPI_DATA_HOME

"$OPENPI_PYTHON" "$ROOT/scripts/evaluate_vla.py" \
  --manifest "$SOURCE_MANIFEST" \
  --subset-spec "$SUBSET" \
  --policy pi05 \
  --policy-name "$POLICY_NAME" \
  --condition paired \
  --max-episodes 12 \
  --modalities language \
  --checkpoint "$CHECKPOINT" \
  --policy-kwargs '{"repo_path":"'"$OPENPI_REPO"'","config_name":"pi05_libero","device":"cuda:0"}' \
  --output "$RESULTS" \
  --diagnostic-dir "$TRACE_ROOT" \
  --camera-height 256 \
  --camera-width 256 \
  --render-gpu-device-id 0

export CUDA_VISIBLE_DEVICES=""
export MUJOCO_GL=disable
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
"$OPENPI_PYTHON" "$ROOT/experiments/shared/codex-039-pi05-openpi-compat/replay_cpu.py" \
  --manifest "$SUBSET" \
  --source-manifest "$SOURCE_MANIFEST" \
  --results "$RESULTS" \
  --trace-root "$TRACE_ROOT" \
  --libero-root "$LIBERO_ROOT" \
  --out "$REPLAY"

"$OPENPI_PYTHON" "$ROOT/experiments/shared/codex-068-v2-pi05-language-paraphrase/aggregate_language_paraphrase.py" \
  --results "$RESULTS" \
  --subset "$SUBSET" \
  --replay "$REPLAY" \
  --out "$AGGREGATION"

echo "Codex 068 retry3 passed: $AGGREGATION"
