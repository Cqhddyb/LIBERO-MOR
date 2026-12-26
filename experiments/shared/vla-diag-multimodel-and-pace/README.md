# VLA-Diag Cross-Model Four-Suite Core & Stage 7 Physical Cadence (`Pace`) Engine (`P0-6`, `P0-7`)

Evaluates `>= 8` representative VLA models on the frozen 20-task / 560-episode four-suite manifest (`manifest_vla_diag_core_v1.json`) and executes the three-level 20 Hz Stage 7 `Pace` paired closed-loop evaluation (`Lockstep`, `Synthetic Latency Injection`, and `Pace-Budgeted Real-Time Closed-Loop`):

- **Process-Isolated Policy Workers** (`policy_ipc_worker.py`): Every model runs inside its own Python virtual environment over a local `socket.socketpair()`, with zero simulator imports inside the policy process (`mujoco_imported_in_worker == False`) and strict white-listed observations.
- **Gate 0.3 Interface & `NC` Audit** (`--mode gate03`): Verifies `max_abs_action_diff == 0.0` on non-consumed modalities (`uses_proprio=false`, single-view, language-free) before running core rollouts.
- **100% Pure-CPU Subprocess Replay** (`--mode core560`): Replays every evaluated trajectory in an isolated `CUDA_VISIBLE_DEVICES=""` headless CPU subprocess.
- **Stage 7 `Pace` Three-Track Closed Loop** (`--mode pace3` & `pace_engine.py`): Measures steady-state `RTX 4090` inference latencies and advances physical control steps at 20 Hz (`50 ms/step`) during inference using the preregistered Zero-Delta Hold / Brake queue-exhaustion policy.

The original P0-6 archive in this directory contains the first eight-policy cohort. The independently audited ten-policy promotion (including TBD-VLA and MolmoAct2-LIBERO) is published as the canonical release under `experiments/shared/codex-079-multimodel-ten-policy-canonical-release/release/`; use its hashed manifest for the ten-model tables.
