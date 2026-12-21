# Stage 8 · SmolVLA On-Manifold Policy-Bootstrapped Clean-Safe Repair

Implements the preregistered Stage 8 on-manifold policy-bootstrapped fine-tuning study ([2026-12-21-stage8-smolvla-onmanifold-bootstrap.md](../2026-12-21-stage8-smolvla-onmanifold-bootstrap.md)) on `SmolVLA` (`lerobot/smolvla_libero`).

Directly addresses the representation–plasticity trade-off uncovered in prior Stage 8 studies (`claude-003`, `claude-004`): updating upstream VLM/state representations is necessary for unseen cross-task visual-language grounding and post-drop recovery, but supervising full-parameter fine-tuning with off-manifold piecewise-linear scripted `oracle` actions induces bimodal Flow Matching velocity conflicts on injected `dev` prompts (`task 1: bbq_sauce` collapsing to `0/5`). This suite replaces off-manifold scripted oracle actions with **100% on-manifold closed-loop `SmolVLA` rollouts** verified on `dev` tasks `0–2` (`strict == True`, `still == 10` tail cut, zero collateral contact `max_other_run < 3`, `sealed_prompt_strings_present = False`) and evaluates full-parameter (`402.7M`) fine-tuning under the exact same `2,000`-step budget on unseen `diagnostic` tasks `3–6` (`4 × 256 = 1,024` pure-CPU-verified trajectories) and 4-suite unsealed clean retention (`4 × 185 = 740` episodes).

Reserved holdout tasks **7–9 (`orange_juice`, `salad_dressing`, `tomato_sauce`) remain strictly sealed** (`0` reads, `0` renders, `0` training, `0` rollouts, and `0` target prompt strings).

## Experimental Arms (Full-Parameter `402.7M`, `2,000` Steps, `B_global = 64`)
- `onmanifold_drop_6p25`: `14` unsealed clean + `1` `dev 0–2` human anchor + `1` `P_onmanifold_drop_recov` (`6.25%` repair).
- `onmanifold_drop_12p5`: `13` unsealed clean + `1` `dev 0–2` human anchor + `2` `P_onmanifold_drop_recov` (`12.5%` repair, dose-matched to scripted `R3_drop_recov`).
- `onmanifold_swap_e1_6p25`: `14` unsealed clean + `1` `dev 0–2` human anchor + `1` `P_onmanifold_swap_e1` (`6.25%` repair, dose-matched to scripted `C1_swap_trim_6p25`).
- `onmanifold_joint_swap_drop_12p5`: `13` unsealed clean + `1` `dev 0–2` human anchor + `1` `P_onmanifold_swap_e1` + `1` `P_onmanifold_drop_recov` (`12.5%` total repair, exact `1:1` per-micro-batch balance, Stage 9 candidate test).

## Scripts
- `collect_onmanifold_rollouts.py`: Sharded collector generating strictly verified, zero-collateral-contact closed-loop `SmolVLA` teacher rollouts on `dev` tasks `0–2` (`swap_e1` from `E1` `t=36` via `R2_swap_ground`; `drop_recov` from confirmed `E4-static` `t=130` via `R3_drop_recov`).
- `merge_onmanifold_pools.py`: Merges sharded `(task, cell)` outputs into verified `80`-episode (`40 original : 40 swapped`) manifests and computes quantitative action-manifold alignment metrics (`bootstrap_collection_summary.json`).
- `train_onmanifold_bootstrap.py`: Equal-budget full-parameter `SmolVLA` trainer with multi-pool per-micro-batch allocation (`--repair-specs`) and strict on-manifold manifest guards.
- `eval_onmanifold_bootstrap.py`: Runs unseen diagnostic (`tasks 3–6`, `256` trajectories/arm) and detailed 4-suite unsealed clean retention (`185` episodes/arm, per-task breakdown).
- `replay_and_score_onmanifold.py`: 16-worker pure-CPU (`CUDA_VISIBLE_DEVICES=""`) physics replay verifier, 13-arm unified Stage 8 comparator, and preregistered dual pass-gate auditor.
- `test_onmanifold_bootstrap.py`: Unit tests covering sealed holdout/prompt guards, on-manifold manifest validation, action-manifold metrics, micro-batch spec parsing, pass-gate logic, and zero-private-path hygiene.

## Published Verified Artifacts
- `bootstrap_collection_summary.json`: Verified on-manifold closed-loop demonstration pools on `dev 0–2` (`P_onmanifold_swap_e1`: `80` eps / `14,105` frames, `box_clip_080_frac=0.0423`; `P_onmanifold_drop_recov`: `80` eps / `15,976` frames, `box_clip_080_frac=0.0386`; `80` unique task-inits each, `sealed_prompt_strings_present=false`).
- `summary.json`: Unified 13-arm Stage 8 summary (`Base_smol`, `R0_ctrl`, `R1..R3`, `C1..C4`, `onmanifold_drop_6p25`, `onmanifold_drop_12p5`, `onmanifold_swap_e1_6p25`, `onmanifold_joint_swap_drop_12p5`) across `1,024` new pure-CPU-verified unseen diagnostic trajectories (`tasks 3–6`) and `740` per-task 4-suite unsealed clean retention episodes, with preregistered dual Stage 9 gate audit.
- `onmanifold_clean_retention.csv`: 13-arm 4-suite unsealed clean retention table with `dev 0–2` per-task breakdown and gate flags.
- `onmanifold_e0_160.csv`: 13-arm Stage 5 `E0` (`160` conditions/arm) breakdown.
- `onmanifold_core48.csv`: 13-arm Stage 6 `Core-48` (`E0`, `E1`, `E4-static`) breakdown.
