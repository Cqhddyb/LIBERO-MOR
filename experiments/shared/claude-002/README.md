# `claude-002` · OpenPI `pi0-fast` Interface Gate, Dev Quartet & Formal Stage 5/6 Diagnostic Battery

Evaluates OpenPI `pi0_fast_libero` (`gs://openpi-assets/checkpoints/pi0_fast_libero`, OpenPI `215abfb`, PaliGemma + FAST discrete autoregressive action tokens + 8-D discretized proprioception, `replan_horizon=10`) under the frozen Stage 5/6 diagnostic protocol and merges it with the 4 sentinel policies from `claude-001` (`INTACT-zero`, `SmolVLA`, `OpenVLA-OFT`, `π0.5`).

Reserved holdout tasks `7–9` (`orange_juice`, `salad_dressing`, `tomato_sauce`) remain strictly sealed (`0` reads, `0` renders, `0` trajectories).

## Scripts & Public Artifacts

- `pifast_worker.py`: Socket-isolated OpenPI `pi0_fast_libero` JAX-CUDA inference worker (no simulator import, ground truth, reward, or `done` signal).
- `run_gate.py` → `pifast_gate_5090.json`: 7-item interface & modality gate (load/contract, `[10, 7]` shape & range, determinism, positive 8-D proprioception + discrete `State:` token consumption, dual-view RGB consumption, `replan_horizon=10` queue scheduling, VRAM ceiling).
- `run_pifast.py`: Atomic quartet evaluator for Step 01 (`--mode dev`, `task 0 / init 0`, `formal_n=0`) and Step 02 (`--mode diagnostic`, `tasks 3–6 / init 0–9`, `formal_n=256`).
- `replay_and_score.py`: Pure-CPU (`CUDA_VISIBLE_DEVICES=""`) physics replay verifier and 5-model scorer producing:
  - `dev_summary.json` (`task 0 / init 0` dev quartet + `replan_horizon=5` dev `E0` sensitivity check, `formal_n=0`)
  - `diagnostic/pifast-{3..6}-{0..9}.json` (40 quartet records, 256 verified formal trajectories)
  - `pifast_conditions.csv` (160 diagnostic cells)
  - `cross_model5_e0_160.csv` (5-model Stage 5 `E0` comparison across 160 cells/model = 800 trajectories)
  - `cross_model5_core48.csv` (5-model Stage 6 Core-48 `E0 / E1 / E4-static` comparison)
  - `summary.json` (unified 5-model summary & OpenPI `pair_1_fm_vs_ar` comparison)
- `test_claude002.py`: Unit tests for scope guards, queue residual math, holdout seal, and zero private paths.
