# VLA-Diag Core Suite v1 (`vla-diag-four-suite-core-probes`)

Implements mandatory deliverables **P0-1, P0-2, P0-3, P0-4, and P0-9** from [`EXPERIMENT_PLAN.md`](../../../EXPERIMENT_PLAN.md) (`v1.0`):

1. **Four-Suite Active Capability Interventions (`P0-1`)**: 20 unsealed independent source tasks (5 per suite across `libero_spatial`, `libero_object`, `libero_goal`, and `libero_10`) with paired `s=0` zero-strength controls (`5` initial states per condition).
2. **Task-Structure-Matched `C1-C5` Core Probes (`P0-2`)**:
   - `C1` Spatial Grounding (`11` source tasks): heterogeneous object XY swap (`libero_object`, `libero_10`) + spatial-relation-preserving landmark-cluster translation (`libero_spatial`, `>= 10 cm` outside the `2x2 cm` training box), plus `swapped_B` on `libero_object` completing `2x2` behavioral-signature quartets.
   - `C2` Counterfactual Language Grounding (`16` source tasks across all `4` suites): bit-identical `qpos == s=0` with instruction rebound to a co-present unsealed target/destination, tracking both `G_new` (counterfactual following) and `G_old` (default-trajectory shortcut).
   - `C3` Closed-Loop Correction & Physical Recovery (`8` source tasks): `C3a_displacement` (`8 cm` online horizontal shift upon `12 cm` approach) and `C3b_grasp_slip` (`15`-step forced gripper release after `2`-step `>= 35 mm` lifted grasp, confirming drop via `>= 15 mm` height loss and `3` contact-free steps).
   - `C4` Multimodal Sensory Dependency (`8` source tasks across all `4` suites): `C4a_exo_target_occl` paired with matched-area non-target background occlusion `C4a_exo_bg_ctrl`, `C4b_wrist_blackout`, and `C4c_proprio_offset` (`+6 cm` observation-only EEF offset).
   - `C5` Temporal & Task-Progress Working Memory (`7` source tasks): `C5a_transient_occl` (`15`-step clean preview + `25`-step target blackout + recovery) and `C5b_subgoal_interrupt` (`20`-step visual interruption immediately after Subgoal 1 completion on `5` two-subgoal `libero_10` tasks, tracking conditional Subgoal 2 completion and Subgoal 1 undo/loop-back).
3. **Auditable Physics-Based Verifier with Privileged-State Isolation (`P0-3`)**:
   - White-listed policy observations only (`instruction`, `remaining`, `steps`, `agentview_image`, `robot0_eye_in_hand_image`, `robot0_eef_pos`, `robot0_eef_quat`, `robot0_gripper_qpos`).
   - Fixed suite step budgets (`spatial=220, object=280, goal=300, libero_10=520` at `20 Hz`).
   - Contact-hygiene scoring consistent with `codex-021`: `strict` (terminal 10 frames), `relaxed` (terminal 10 frames allowing designated receivers/fixtures), `strict20` (20 frames `[t, t+20)` after first 10-frame strict streak `t` with explicit `followed` denominator), and `other_run3` (`>= 3` consecutive collateral contact frames).
   - `CUDA_VISIBLE_DEVICES=""` pure-CPU deterministic physics replay verification.
4. **Automated `Diagnostic Card` & Task-Clustered Paired Statistics (`P0-4`, `P0-9`)**:
   - Zero-manual-editing `diagnostic_card.py` converting trajectory event logs + `artifacts/model_io_contracts.json` into machine-readable per-model `Diagnostic Card` JSON, CSV/Markdown multi-dimensional tables (preserving `NC` and `Single-View` tags without collapsing into a single composite score), 20-task clustered paired bootstrap 95% CIs (`B = 10,000`), and leave-one-suite-out / Kendall's $\tau_b$ rank-stability audits.

**Sealed Holdout Compliance**: `libero_object` tasks `7-9` (`orange_juice`, `salad_dressing`, `tomato_sauce`) remain 100% untouched (`0` reads, `0` renders, `0` prompts, `0` rollouts).

