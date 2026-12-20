# Claude 004 · Stage 8 Clean-Safe Modality-Aligned & Expert-Isolated Repair Ablation

Implements the preregistered Stage 8 clean-retention & bimodal Flow Matching ablation (`experiments/shared/2026-12-20-claude-004-stage8-clean-safe-ablation.md`) on `SmolVLA` (`lerobot/smolvla_libero`), training strictly on `dev` tasks `0–2` (`alphabet_soup`, `bbq_sauce`, `butter`) and evaluating on unseen `diagnostic` tasks `3–6` (`chocolate_pudding`, `cream_cheese`, `ketchup`, `milk`) plus 4-suite unsealed clean retention (`185` episodes/arm), while keeping reserved holdout tasks **7–9 (`orange_juice`, `salad_dressing`, `tomato_sauce`) strictly sealed** (`0` reads, `0` renders, `0` training, `0` rollouts, and `0` target prompt strings).

## Scripts
- `collect_clean_safe_demos.py`: Collects tail-trimmed (`still == 10` cut, eliminating `~33` idle post-release hover frames), sealed-prompt-free (`exclude_sealed_prompts=True`) `dev` (`tasks 0–2`) demonstration pools (`D_swap_trim`: `80` episodes, `40 original + 40 swapped`; `D_full_drop_trim`: `80` full-prefix `t=0..110` + post-drop `t=131..still==10` recovery episodes).
- `train_stage8_clean_safe.py`: Equal-budget (`2,000` steps, `B_global=64`, `peak_lr=1.5e-5`, `seed=60400`) SmolVLA trainer supporting in-domain `dev 0–2` human clean anchor micro-batches (`14 + 1 + 1` = `6.25%` repair), multi-pool joint training (`D_swap_trim + D_full_drop_trim`), and `--expert-only` parameter isolation (`99.85M` Flow Matching Action Expert trainable, VLM + `state_proj` frozen).
- `eval_stage8_clean_safe.py`: Evaluates all arms across `256` formal diagnostic trajectories (`tasks 3–6`) and `185` unsealed 4-suite clean retention episodes (with per-task clean breakdown for `libero_object[0..6]` audit).
- `replay_and_score_claude004.py`: Independent 16-worker pure-CPU (`CUDA_VISIBLE_DEVICES=""`) frame-by-frame physics replay verifier and 10-arm unified Stage 8 comparator (comparing `claude-003` baselines `Base_smol`, `R0_ctrl`, `R1..R3` against `claude-004` `C1..C4`).
- `test_claude004.py`: Unit tests enforcing sealed holdout & sealed prompt exclusion, tail-trimming & full-prefix concatenation invariants, parameter-isolation masks, and zero-private-path hygiene.

## Published Verified Artifacts
- `demo_collection_summary.json`: Tail-trimmed (`still == 10`), sealed-prompt-free (`sealed_prompt_strings_present=false`) `dev 0–2` demonstration pools (`D_swap_trim`: `80` eps / `16,180` frames; `D_full_drop_trim`: `80` eps / `24,977` frames).
- `summary.json`: Unified 9-arm Stage 8 summary (`Base_smol`, `R0_ctrl`, `R1..R3`, `C1..C4`) across `1,024` new pure-CPU-verified unseen diagnostic trajectories (`tasks 3–6`) and `740` detailed 4-suite unsealed clean retention episodes.
- `claude004_clean_retention.csv`: 9-arm 4-suite unsealed clean retention table with explicit `-5.0 pp` gate evaluation.
- `claude004_e0_160.csv`: 9-arm Stage 5 `E0` (`160` conditions/arm) breakdown.
- `claude004_core48.csv`: 9-arm Stage 6 `Core-48` (`E0`, `E1`, `E4-static`) breakdown.

