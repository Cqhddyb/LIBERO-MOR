# Claude 003 · Stage 8 Clean-Safe Factorized Repair Recipes (`dev` Tasks 0–2 → `diagnostic` Tasks 3–6)

Implements the preregistered Stage 8 equal-budget repair study (`experiments/shared/2026-12-19-claude-003-stage8-repair-recipes.md`) on the `SmolVLA` (`lerobot/smolvla_libero`) backbone while keeping reserved holdout tasks **7–9 (`orange_juice`, `salad_dressing`, `tomato_sauce`) strictly sealed** across demo collection, clean replay, clean retention evaluation, and diagnostic evaluation.

## Scripts
- `collect_dev_demos.py`: Collects 3 strictly matched (`120` verified episodes each) repair demonstration pools exclusively from `dev` tasks `0–2` (`alphabet_soup`, `bbq_sauce`, `butter`) using the `codex-004` oracle controller (`D_cf_lang`, `D_swap_ground`, `D_drop_recov`).
- `train_stage8_smolvla.py`: Equal-budget (`2,000` steps, `B_global=64`, `peak_lr=1.5e-5`, `87.5%` unsealed 37-task clean replay + `12.5%` targeted repair demos) resumable BF16/SDPA trainer for `R0_ctrl`, `R1_cf_lang`, `R2_swap_ground`, and `R3_drop_recov`.
- `eval_stage8_smolvla.py`: Evaluates all arms (plus zero-training `R_inf_h5`) on (a) all `256` formal diagnostic trajectories (`tasks 3–6`, `160` `E0` + `48` `E1` + `48` `E4-static`) with atomic `.npz`/`.raw.json` archiving, and (b) `185` unsealed 4-suite clean retention episodes (`libero_spatial` 50 + `libero_goal` 50 + `libero_10` 50 + `libero_object[0..6]` 35).
- `replay_and_score_stage8.py`: Independent pure-CPU (`CUDA_VISIBLE_DEVICES=""`) frame-by-frame physics replay verifier and multi-arm comparison aggregator.
- `test_claude003.py`: Unit tests enforcing sealed holdout guards (`tasks 7–9`), split isolation, equal-budget mix accounting, and zero-private-path hygiene.

## Published Verified Artifacts
- `demo_collection_summary.json`: Dev-only (`tasks 0–2`) oracle demo pool audit (`120` verified episodes / `28,200` frames each for `D_cf_lang`, `D_swap_ground`, `D_drop_recov`; `diagnostic_tasks_touched=false`, `sealed_holdout_touched=false`).
- `summary.json`: Full 6-arm Stage 8 summary (`Base_smol`, `R_inf_h5`, `R0_ctrl`, `R1_cf_lang`, `R2_swap_ground`, `R3_drop_recov`) across `1,280` new pure-CPU-verified unseen diagnostic trajectories (`tasks 3–6`) and `1,110` unsealed 4-suite clean retention episodes.
- `stage8_clean_retention.csv`: 4-suite unsealed clean retention comparison (`37` tasks × `5` seeds = `185` episodes/arm).
- `stage8_e0_160.csv`: Stage 5 `E0` 160-condition quartet & cell breakdown across all 6 arms.
- `stage8_core48.csv`: Stage 6 `Core-48` 3-probe (`E0`, `E1`, `E4-static`) breakdown across all 6 arms.

