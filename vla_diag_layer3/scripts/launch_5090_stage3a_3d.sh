#!/usr/bin/env bash
# VLA-Diag v2.0 — Multi-GPU Launcher for 5090-12~15 (4x 8x RTX 5090 = 32 GPUs, /data)
#                 and H20-2 / H20-3 (2x 8x H20-3e 141 GB HBM3, /data2)
#
# Verified Cluster Topology (eval-v2-execution-plan.md Sec. 4):
#   - 5090-12, 5090-13, 5090-14, 5090-15: 8x RTX 5090 (32 GB/GPU, 256 GB/node), write under /data
#   - H20-2, H20-3: 8x H20-3e (141 GB/GPU), write STRICTLY under /data2 (H20-3 / is 97% full — NEVER ~!)
#
# Modes:
#   1) Single-node 8-GPU (default on 5090-13/5090-14):
#        MODE=local_8gpu GPU_IDS="0 1 2 3 4 5 6 7" bash launch_5090_stage3a_3d.sh
#   2) Multi-node global sharding across 5090-12~15 (e.g. 24 or 32 GPUs total):
#        MODE=multi_node NODE_SHARD_OFFSET=0 GLOBAL_NUM_SHARDS=24 GPU_IDS="0 1 2 3 4 5 6 7" bash ...
#   3) H20-2 / H20-3 escalation (7B BF16 LoRA / Full-FT / heavy Stage 3D IG):
#        MODE=h20_8gpu OUT_DIR=/data2/chenqihang/vla-diag/artifacts/... bash launch_5090_stage3a_3d.sh
#   4) Stage 3D-Zero single-GPU probe capture:
#        STAGE=3D GPU_IDS="0" OPERATOR=motion_blur SEVERITY=3 bash launch_5090_stage3a_3d.sh
set -euo pipefail

STAGE="${STAGE:-3A}"
MODE="${MODE:-local_8gpu}"
VLA_DIAG_ROOT="${VLA_DIAG_ROOT:-/data/chenqihang/vla-diag}"
LIBERO_REPO="${LIBERO_REPO:-${VLA_DIAG_ROOT}/repos/LIBERO-MOR}"
LAYER3_ROOT="${LAYER3_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
PYTHON_BIN="${PYTHON_BIN:-${VLA_DIAG_ROOT}/envs/libero_sim/bin/python}"
if [[ ! -x "${PYTHON_BIN}" ]]; then
  PYTHON_BIN="$(command -v python3 || command -v python)"
fi
POLICY="${POLICY:-openvla_oft}"
POLICY_NAME="${POLICY_NAME:-OpenVLA-OFT}"
PARADIGM="${PARADIGM:-continuous_regression}"
CHECKPOINT="${CHECKPOINT:-${VLA_DIAG_ROOT}/checkpoints/openvla-7b-oft-finetuned-libero-spatial-object-goal-10}"
CONTROL="${CONTROL:-3A-1}"
OPERATOR="${OPERATOR:-motion_blur}"
SEVERITY="${SEVERITY:-3}"
SUITE="${SUITE:-libero_spatial}"
N_SEEDS="${N_SEEDS:-5}"
CAMERA_HEIGHT="${CAMERA_HEIGHT:-256}"
CAMERA_WIDTH="${CAMERA_WIDTH:-256}"
GPU_IDS="${GPU_IDS:-0 1 2 3 4 5 6 7}"
OUT_DIR="${OUT_DIR:-${VLA_DIAG_ROOT}/artifacts/layer3/stage${STAGE}_${POLICY_NAME}_${CONTROL}_${SUITE}}"

# Guardrail: H20-3 root filesystem (/) is 97% full — refuse writing under $HOME on H20 nodes.
if [[ "${MODE}" == "h20_8gpu" && "${OUT_DIR}" == "${HOME}"* ]]; then
  echo "[FATAL] Refusing to write OUT_DIR=${OUT_DIR} under \$HOME on H20 node (/ is 97% full on H20-3). Use /data2/..." >&2
  exit 1
fi

export PYTHONPATH="${LAYER3_ROOT}:${LIBERO_REPO}:${PYTHONPATH:-}"
export PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True"
export MUJOCO_GL="egl"
export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"

mkdir -p "${OUT_DIR}"

if [[ "${STAGE}" == "3D" ]]; then
  read -r -a GPUS <<< "${GPU_IDS}"
  GPU="${GPUS[0]}"
  echo "[Stage 3D-Zero] Running UnifiedProbeDriver on GPU ${GPU} (${PYTHON_BIN}) -> ${OUT_DIR}"
  CUDA_VISIBLE_DEVICES="${GPU}" "${PYTHON_BIN}" -m vla_diag_layer3.run_stage3d_zero \
    --mode collect-libero \
    --libero-repo "${LIBERO_REPO}" \
    --policy "${POLICY}" \
    --model-name "${POLICY_NAME}" \
    --paradigm "${PARADIGM}" \
    --checkpoint "${CHECKPOINT}" \
    --operator "${OPERATOR}" \
    --severity "${SEVERITY}" \
    --suites "${SUITE}" \
    --n-seeds "${N_SEEDS}" \
    --camera-height "${CAMERA_HEIGHT}" \
    --camera-width "${CAMERA_WIDTH}" \
    --render-gpu-device-id 0 \
    --cache-path "${OUT_DIR}/probe_cache_${POLICY_NAME}_${OPERATOR}_S${SEVERITY}.npz" \
    --output-json "${OUT_DIR}/layer3_attribution_report.json"
  exit 0
fi

read -r -a GPUS <<< "${GPU_IDS}"
LOCAL_GPUS="${#GPUS[@]}"

if [[ "${MODE}" == "local_8gpu" || "${MODE}" == "h20_8gpu" || "${MODE}" == "local_4gpu" ]]; then
  NUM_SHARDS="${LOCAL_GPUS}"
  SHARD_OFFSET=0
  AGGREGATE_LOCAL=1
elif [[ "${MODE}" == "multi_node" ]]; then
  NUM_SHARDS="${GLOBAL_NUM_SHARDS:-32}"
  SHARD_OFFSET="${NODE_SHARD_OFFSET:-0}"
  AGGREGATE_LOCAL=0
else
  # Legacy single-GPU standalone shard
  NUM_SHARDS="${NUM_SHARDS:-8}"
  SHARD_OFFSET="${SHARD_IDX:-0}"
  GPUS=("${CUDA_VISIBLE_DEVICES:-0}")
  LOCAL_GPUS=1
  AGGREGATE_LOCAL=0
fi

PIDS=()
for IDX in "${!GPUS[@]}"; do
  GPU="${GPUS[${IDX}]}"
  GLOBAL_IDX=$((SHARD_OFFSET + IDX))
  echo "[${MODE} shard ${GLOBAL_IDX}/${NUM_SHARDS}] GPU ${GPU} (${CAMERA_HEIGHT}x${CAMERA_WIDTH}) -> ${OUT_DIR}/shard_${GLOBAL_IDX}.jsonl"
  CUDA_VISIBLE_DEVICES="${GPU}" "${PYTHON_BIN}" -m vla_diag_layer3.run_stage3a \
    --libero-repo "${LIBERO_REPO}" \
    --policy "${POLICY}" \
    --policy-name "${POLICY_NAME}" \
    --checkpoint "${CHECKPOINT}" \
    --control "${CONTROL}" \
    --suites "${SUITE}" \
    --n-seeds "${N_SEEDS}" \
    --camera-height "${CAMERA_HEIGHT}" \
    --camera-width "${CAMERA_WIDTH}" \
    --render-gpu-device-id 0 \
    --shard-index "${GLOBAL_IDX}" \
    --num-shards "${NUM_SHARDS}" \
    --resume \
    --output-jsonl "${OUT_DIR}/shard_${GLOBAL_IDX}.jsonl" \
    > "${OUT_DIR}/shard_${GLOBAL_IDX}.log" 2>&1 &
  PIDS+=("$!")
done

for PID in "${PIDS[@]}"; do
  wait "${PID}"
done

if [[ "${AGGREGATE_LOCAL}" -eq 1 ]]; then
  echo "[${MODE}] All ${NUM_SHARDS} shards complete. Aggregating -> ${OUT_DIR}/layer3a_controls.json"
  "${PYTHON_BIN}" -m vla_diag_layer3.run_stage3a \
    --analyze-jsonl "${OUT_DIR}"/shard_*.jsonl \
    --output-json "${OUT_DIR}/layer3a_controls.json"
else
  echo "[${MODE}] Completed local shards [${SHARD_OFFSET}..$((SHARD_OFFSET + LOCAL_GPUS - 1))] of ${NUM_SHARDS}."
fi
