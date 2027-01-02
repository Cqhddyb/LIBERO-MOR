# VLA-Diag / LIBERO-MOR

**Beyond Success Rates: Capability Probes, Automated Diagnostic Cards, Physical Cadence, and Multimodal Robustness for Vision-Language-Action Policies**

[Overview](#overview) · [VLA-Diag Core Suite & Diagnostic Card](#vla-diag-core-suite-and-automated-diagnostic-card) · [Cross-Model & Pace Results](#cross-model-diagnostic-cards-and-stage-7-pace-results) · [Known-Fault Calibration](#known-fault-blind-calibration) · [Stage 8 Intervention Audit](#stage-8-13-arm-intervention-and-clean-retention-audit) · [CPU-Only Claim Verification](#cpu-only-claim-and-reproducibility-verification) · [Installation](#installation) · [LIBERO-MOR v1 (13,400 Episodes)](#libero-mor-v1-multimodal-robustness-protocol-13400-episodes) · [Custom Policies](#adding-a-custom-policy) · [Repository Structure](#repository-structure)

**Read the results:** [Ten native policies and the separate RUA evaluations](experiments/shared/codex-500-public-evidence-map/README.md) · [Core capabilities](experiments/shared/codex-024-b3/ten_policy/table1_multidim_capabilities.md) · [Paired 20 Hz results](experiments/shared/codex-024-b3/ten_policy/table2_stage7_pace_closed_loop.md). The eight-policy tables below are the original snapshot.

**Test your own model:** [VLA-Diag Core self-check](docs/vla_diag_quickstart.md) - run the CPU example, implement one adapter, then verify a physical smoke run and read the diagnostic card.

**Test a continuous Direct or Hybrid policy:** [RUA quickstart](docs/vla_diag_rua_start.md) - start with `python -B -I -S scripts/vla_diag_rua.py example --text`. Use the same adapter to test paired pushes or counted touches, then audit both clocks and who actually wrote each action. `python -B -I -S scripts/vla_diag_rua.py example live --text` verifies a [measured 8B supervisor](experiments/shared/codex-413-rua-live-takeover/README.md) without running a model.

**Export process-only contrasts:** [Portable quartet kit](experiments/shared/codex-440-atlas-process-quartet-kit/README.md) - export 31 qualified starts (124 requests), then rejudge counted touches and height-specific lifts without a simulator. The idle controls pass the nominal endpoint, not the requested process.

**Test a return-to-start instruction:** [Drawer stroke kit](experiments/shared/codex-498-atlas-drawer-excursion/README.md) - export six matched 4/8 cm pairs. All six idle controls satisfy the final return window; none satisfies either motion request. Rejudge your own complete host logs with no simulator.

**Compare process robustness:** [Atlas matched card](experiments/shared/codex-109-atlas-matched-process-card/README.md) - verify seven native perturbations against the same clean requests, or score your own verified events. Set-valued instructions are reported separately.

**Check cross-workspace coverage:** [Atlas four-workspace card](experiments/shared/codex-110-atlas-four-workspaces/README.md) - distinguish 80 scene-specific requests from 30 repeated goals and check which goals hold across workspaces.

**Count distinct tasks before comparing panels:** [Four-panel process inventory](experiments/shared/codex-425-atlas-process-coverage/README.md) - 2,312 requests, 386 grounded instructions and six work surfaces. Of 466 continuous-control requests, 124 differ only in their instructions within each group. Check complete native receipts or inspect the [earlier three-panel snapshot](experiments/shared/codex-408-atlas-cross-panel-census/README.md); qualification is not a model score.

**Audit measured task coverage:** [Six-workspace Atlas inventory](experiments/shared/codex-262-atlas-placement-inventory/README.md) - 1,518 measured clean placement requests cover 350 distinct goals, 306 start designs and 302 workspace–object graphs, not 302 rooms. TBD-VLA and MolmoAct2 share 1,494 requests. Recount the evidence or check a subset without a GPU.

**Check whether the right object moved:** [Reciprocal alignment tasks and standalone judge](experiments/shared/codex-367-atlas-depth-alignment/README.md) - 91 matched starts, 182 instructions, 12 ordered meanings. These are physical controls for a new task family, not policy scores.

**Check who was touched and how often:** [Counted-contact Direct / Hybrid evaluator](experiments/shared/codex-412-atlas-contact-hybrid-host/README.md) - 15 matched starts with four instructions each, one terminal predicate and a process judge. Score a real transport negative control on CPU or plug in a policy.

**Check execution order, not just the end state:** [Ordered alignment kit](experiments/shared/codex-390-atlas-order-kit/README.md) - 32 matched starts, each with two instructions sharing the same goal. [Hybrid actuation after hand-back](experiments/shared/codex-392-rua-delivery-card/README.md) separates permission, delivery and recovery on two of those starts. Physical calibration only.

**Check a visual tool agent:** [Paired menu kit](experiments/shared/codex-396-rua-menu-kit/README.md) compares the same images and instructions under two tool orders. [Online recovery after hand-back](experiments/shared/codex-394-rua-visual-return/README.md) separately measures false triggers, missed faults and actual rescues in simulation.

**Run a new policy:** [Native entry and sample](experiments/shared/codex-257-atlas-policy-entry/README.md) · [410 matched requests](experiments/shared/codex-236-atlas-native-start-kit/README.md) · [Single-object and joint outcomes on two low surfaces](experiments/shared/codex-191-atlas-low-second-policy/README.md). Keep [shared receivers](experiments/shared/codex-244-atlas-joint-breadth/README.md) and the [complement](experiments/shared/codex-245-atlas-native-complement/README.md) separate when reporting scores.

**Check whether two skills combine:** [Matched single and dual tasks](experiments/shared/codex-172-atlas-component-controls/README.md) - score your own model or try six verified requests at one start. Report missing evidence separately from failed attempts.

**Test a tool agent on both panels:** [Routed and supplied decisions](experiments/shared/codex-141-rua-joint-interface/README.md) - connect a stateless worker, [rebuild the cameras from assets](experiments/shared/codex-139-rua-clean-rebuild/README.md), and distinguish [selective recovery from always retrying](experiments/shared/codex-138-rua-missing-aperture/README.md).

**Test a hand-back decision:** [RUA Hand-back 136](experiments/shared/codex-127-rua-handback-suite/README.md) - run `python scripts/vla_diag_rua_selector.py self-check`, then compare a new selector against fixed-action and log-only controls.

**Evaluate a tool agent:** [Run a process card](experiments/shared/codex-167-rua-process-card/README.md) for routing, recovery, self-report and changed goals. Compare [unreliable tool reports](experiments/shared/codex-185-rua-tray-report-reliance/README.md) and [takeovers at equal cost](experiments/shared/codex-186-rua-takeover-budget/README.md). The [RUA quickstart](docs/vla_diag_rua_quickstart.md) also covers live trials and the separate RoboRSIBench/ASPIRE plugin.

For model download links, external simulator assets, checkpoint-version caveats, and server migration instructions, see [Asset downloads and migration](docs/ASSETS.md). For benchmark governance, preregistration boundaries, and milestone tracking, see [`EXPERIMENT_PLAN.md`](EXPERIMENT_PLAN.md) and [`experiments/shared/ROADMAP.md`](experiments/shared/ROADMAP.md).

---

## Overview

Most Vision-Language-Action (VLA) benchmarks collapse an entire physical interaction into a single static endpoint success bit under lockstep simulation. Two policies can achieve nearly identical clean success rates while differing fundamentally in spatial grounding, counterfactual language binding, closed-loop slip recovery, sensory-channel reliance, working memory, or real-time 20 Hz control cadence.

This repository provides two complementary, version-locked evaluation layers built on the four LIBERO manipulation suites (`libero_spatial`, `libero_object`, `libero_goal`, and `libero_10`):

| Release Layer | Specification Manifest | Scope & Scale | Primary Purpose |
| --- | --- | --- | --- |
| **VLA-Diag (`v2.0`)** | [`manifest_vla_diag_core_v1.json`](experiments/shared/vla-diag-four-suite-core-probes/manifest_vla_diag_core_v1.json)<br>(`dfc176704701...`) | **20** unsealed independent source tasks across 4 suites (**560** core episodes/model) + **Stage 7 20 Hz `Pace`** (**156** four-track closed-loop episodes/model) + **52-subject blind fault calibration** + **13-arm Stage 8 intervention audit** | Behavioral probes (`C1–C5`), automated **Diagnostic Cards**, 20 Hz budgeted execution, CPU replay checks on applicable Core episodes and a separate intervention audit |
| **LIBERO-MOR (`v1.0`, Frozen)** | [`benchmark_manifest.json`](benchmark_manifest.json)<br>(`2b1caa800b6f...`) | **40** original tasks × **22** perturbations × **3** severities × **5** seeds (**13,200** perturbed + **200** paired clean = **13,400** unique episodes/model) | Broadband multimodal perturbation stress-testing across vision, language, proprioception, action execution, and environment dynamics |

**Strict Evidence & Holdout Boundaries:**
- **Sealed Holdout:** `libero_object` tasks `7–9` (`orange_juice`, `salad_dressing`, `tomato_sauce`) remain strictly sealed across all VLA-Diag `v2.0` probe development, calibration, multi-model evaluation, and Stage 8 training/auditing (`0` reads, `0` renders, `0` prompts, `0` rollouts).
- **Frozen Assets Preserved:** The `v1.0` `benchmark_manifest.json` specification, paired denominators, and historical rollout records remain unmodified.
- **Honest Modality Accounting (`NC`):** Non-consumed input modalities (e.g., `uses_proprio=false`, single-view external-camera-only policies, or language-free world models) are empirically verified via **Gate 0.3** (`max_abs_action_diff == 0.0` under perturbation), marked `NC`, and excluded from applicable denominators—never imputed as zero or rewarded via composite scalar averages.

---

## VLA-Diag Core Suite and Automated Diagnostic Card

```text
Frozen 20-task Core Manifest (manifest_vla_diag_core_v1.json)
        ↓
Auditable Physics Wrapper (s=0 bit-exact identity, fixed 20 Hz suite budgets,
white-listed observations over socketpair IPC; zero MuJoCo imports in policy worker)
        ↓
Task-Structure-Matched Active Interventions (C1–C5) + Stage 7 20 Hz Pace Engine
        ↓
Contact-Hygiene Scoring (strict, relaxed, strict20/followed, other_run3)
+ CPU terminal-state replay for applicable Core episodes (CUDA_VISIBLE_DEVICES="")
        ↓
Automated Diagnostic Card Generator (JSON + Tables + Figures + Task-Clustered CIs)
```

### Task-Structure-Matched `C1–C5` Core Probes (`560` Episodes / Full-Modality Model)

Rather than applying uniform noise blindly to incompatible scenes, VLA-Diag selects physically admissible interventions matched to each task family's geometry, articulated fixtures, and subgoal structure ([`feasibility_audit_summary.json`](experiments/shared/vla-diag-four-suite-core-probes/feasibility_audit_summary.json)):

| Dimension | Probe IDs | Independent Source Tasks | Episodes / Model | Physical / Sensor Intervention & Readout |
| --- | --- | ---: | ---: | --- |
| **Clean Baseline** | `s0` | **20** (`5` per suite) | `100` | Bit-exact zero-strength reference (`20/20` state & RGB identity verified) |
| **`C1` Spatial Grounding** | `C1_spatial`, `C1C2_swapped_B` | **11** (`5 spatial`, `5 object`, `1 libero_10`) | `55` + `25` | Exact two-object `qpos` XY swap on heterogeneous scenes + relation-preserving landmark-cluster translation (`±10–12 cm` outside the `2×2 cm` initial box) on homogeneous `libero_spatial` bowls; completes `2×2` behavioral quartets on `libero_object` |
| **`C2` Counterfactual Language** | `C2_rebind` | **16** (`5 spatial`, `5 object`, `4 goal`, `2 libero_10`) | `80` | Bit-identical initial `qpos == s0` with instruction rebound to a co-present unsealed target or destination; tracks counterfactual completion (`G_new`) vs. default-trajectory shortcut (`G_old`) (`NC` for language-free policies) |
| **`C3` Closed-Loop Recovery** | `C3a_displacement`, `C3b_grasp_slip` | **8** (`3 object`, `3 goal`, `2 libero_10`) | `40` + `40` | `C3a`: collision-free `8 cm` online tabletop shift when EEF first enters `12 cm` target proximity.<br>`C3b`: `15`-step forced gripper release after `2`-step lifted grasp (`Δz ≥ 35 mm`), tracking confirmed drop, re-grasp, re-lift, and completion |
| **`C4` Sensory Dependency** | `C4a_exo_target_occl`, `C4a_exo_bg_ctrl`, `C4b_wrist_blackout`, `C4c_proprio_offset` | **8** (`2` per suite) | `40 × 4` | Zero `qpos` modification. `C4a` masks the projected 3D target bbox in `agentview_image` paired against an **equal-pixel-area disjoint background mask** (`C4a_exo_bg_ctrl`); `C4b` zeros `robot0_eye_in_hand_image` (`NC` for single-view); `C4c` adds `+6 cm` observation-only `eef_pos` offset (`NC` when Gate 0.3 verifies zero consumption) |
| **`C5` Temporal & Progress Memory** | `C5a_transient_occl`, `C5b_subgoal_interrupt` | **7** (`5 libero_10`, `2 goal`) | `35` + `25` | `C5a`: `15`-step clean preview followed by `25`-step (`1.25 s`) target occlusion and visual restoration.<br>`C5b`: `20`-step (`1.0 s`) visual blackout triggered at exact `Subgoal 1` completion across `5` two-subgoal `libero_10` tasks, measuring conditional `Subgoal 2` completion and `Subgoal 1` loop-back/undo |

### Auditable Physics Verifier & Process Isolation

- **Privileged-State Isolation:** Every evaluated policy runs inside its own upstream environment via [`policy_ipc_worker.py`](experiments/shared/vla-diag-multimodel-and-pace/policy_ipc_worker.py) over a local `socketpair` IPC boundary (`mujoco_imported_in_worker == False`), receiving only white-listed observations (`instruction`, `remaining`, `steps`, `agentview_image`, `robot0_eye_in_hand_image`, `robot0_eef_pos`, `robot0_eef_quat`, `robot0_gripper_qpos`).
- **Contact-Hygiene & Retention Scoring:** Fixed 20 Hz horizons (`spatial=220`, `object=280`, `goal=300`, `libero_10=520`) without early `done` truncation, distinguishing `strict` (final 10 steps target-satisfied with zero monitored finger contact), `relaxed` (allowing designated container/fixture contact), `strict20` (20 consecutive strict steps `[t, t+20)` after the first 10-step strict streak `t`, reported with explicit `followed` denominator), and `other_run3` (`≥ 3` consecutive collateral non-target contact steps).
- **Behavioral Quartet Signatures (`2×2`):** First-grasp target choices across `(original_A, original_B, swapped_A, swapped_B)` classify observable selection patterns (`ABAB` target-consistent, `ABBA` instruction-indexed original-slot selection, `AABB` fixed spatial-slot preference, `AAAA` default-target lock). These are reported strictly as **observable behavioral evidence**, not direct proof of internal representations.

---

## Cross-Model Diagnostic Cards and Stage 7 `Pace` Results

**Ten-policy release.** The [paired results and coverage table](experiments/shared/codex-500-public-evidence-map/README.md) includes TBD-VLA and MolmoAct2-LIBERO. The ten policies have **5,255 applicable Core outcomes** (345 `NC` slots) and **1,560 Stage 7 outcomes** (39 conditions × 4 tracks × 10). The audit records exact CPU terminal-state agreement for applicable Core episodes. The two added policies also have 312 verified Pace replays; the same coverage is not established for the original eight Pace runs. See [replication and hardware limits](experiments/shared/codex-024-b3/README.md).

### Historical eight-policy snapshot

The original 8 policies passed **Gate 0.3** reset determinism (`max_abs_diff = 0.0`) and non-consumed modality `NC` verification. The reported platform was local RTX 4090; render/inference device co-location was not independently verified. In this cohort, **100% of applicable core rollouts (`4,135 / 4,135` episodes)** passed independent pure-CPU subprocess physics replay with exact terminal-state agreement ([`multimodel_audit_manifest.json`](experiments/shared/vla-diag-multimodel-and-pace/multimodel_audit_manifest.json)).

![VLA-Diag Diagnostic Cards Overview](experiments/shared/vla-diag-multimodel-and-pace/diagnostic_cards_overview.svg)

### Table 1: Eight-Model Multidimensional Capability Matrix

Values report strict success rates (`k/n`) and 20-task clustered paired bootstrap 95% confidence intervals (`B = 10,000`) from [`table1_multidim_capabilities.md`](experiments/shared/vla-diag-multimodel-and-pace/table1_multidim_capabilities.md). Dimensions are intentionally kept separate rather than collapsed into a scalar leaderboard.

| Model | Paradigm (`K / H`) | Clean (`s=0`) | `C1` Spatial | `C2` Language | `C3` Recovery | `C4` Sensor | `C5` Memory | `2×2` Signature | Stage 7 `Pace` (`Lockstep → 20 Hz`) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **OpenVLA-OFT** | Prismatic-7B + L1 parallel chunk (`8/8`) | `33.0% (33/100) [25.0,41.0]` | `7.3% (4/55) [1.8,12.7]` | `6.2% (5/80) [1.2,11.2]` | `33.8% (27/80) [25.0,43.8]` | `14.2% (17/120) [8.3,20.0]` | `16.7% (10/60) [3.3,30.0]` | `AABB (18/25)` | `23.1% → 41.0% (RTF=0.24)` |
| **π0.5** (`pi05`) | PaliGemma + Flow Matching (`10/5`) | `76.0% (76/100) [67.0,84.0]` | `34.5% (19/55) [21.8,50.9]` | `48.8% (39/80) [32.5,63.7]` | `66.2% (53/80) [56.2,77.5]` | `40.0% (32/80) [33.8,46.2]*` | `60.0% (36/60) [38.3,78.3]` | `mixed_or_partial (18/25)` | `74.4% → 71.8% (RTF=0.30)` |
| **UniVLA** | Discrete latent action + 12-step decoder (`12/1`) | `54.0% (54/100) [40.0,69.0]` | `3.6% (2/55) [0.0,7.3]` | `30.0% (24/80) [16.2,43.8]` | `21.2% (17/80) [11.2,31.2]` | `0.0% (0/40) [0.0,0.0]*` | `25.0% (15/60) [5.0,45.0]` | `mixed_or_partial (20/25)` | `35.9% → 2.6% (RTF=0.87)` |
| **GR00T-N1.7-LIBERO** | Cosmos-Reason2-2B + Flow DiT (`16/8`) | `63.0% (63/100) [54.0,72.0]` | `14.5% (8/55) [1.8,27.3]` | `30.0% (24/80) [16.2,38.8]` | `27.5% (22/80) [18.8,36.2]` | `28.3% (34/120) [20.0,36.7]` | `36.7% (22/60) [18.3,53.3]` | `ABBA (15/25)` | `43.6% → 35.9% (RTF=0.23)` |
| **CogACT-Libero** | Qwen2.5-7B + ViT-L/14 + DiT (`16/8`) | `81.0% (81/100) [70.0,91.0]` | `23.6% (13/55) [7.3,40.0]` | `63.7% (51/80) [48.8,77.5]` | `45.0% (36/80) [38.8,53.8]` | `0.0% (0/40) [0.0,0.0]*` | `40.0% (24/60) [20.0,56.7]` | `mixed_or_partial (18/25)` | `59.0% → 53.8% (RTF=0.30)` |
| **pi0-fast** | PaliGemma + FAST autoregressive DCT (`10/10`) | `79.0% (79/100) [70.0,88.0]` | `36.4% (20/55) [29.1,43.6]` | `60.0% (48/80) [45.0,72.5]` | `66.2% (53/80) [53.8,80.0]` | `40.8% (49/120) [35.0,46.7]` | `31.7% (19/60) [8.3,63.3]` | `ABBA (15/25)` | `74.4% → 25.6% (RTF=0.85)` |
| **SmolVLA** | SmolVLM2-500M + Flow Matching (`50/10`) | `53.0% (53/100) [38.0,68.0]` | `3.6% (2/55) [0.0,10.9]` | `18.8% (15/80) [6.2,26.2]` | `17.5% (14/80) [10.0,25.0]` | `29.2% (35/120) [15.8,42.5]` | `41.7% (25/60) [16.7,68.3]` | `mixed_or_partial (18/25)` | `25.6% → 35.9% (RTF=0.36)` |
| **INTACT-zero** | Search-free JEPA world model (`16/8`) | `68.0% (68/100) [56.0,79.0]` | `9.1% (5/55) [0.0,23.6]` | `NC` | `3.8% (3/80) [1.2,7.5]` | `52.5% (42/80) [38.8,66.2]*` | `35.0% (21/60) [20.0,48.3]` | `NC` | `51.3% → 51.3% (RTF=0.02)` |

> `*` Indicates that Gate 0.3 verified zero-difference non-consumed `C4` sub-probes (e.g., single-view `C4b` for `UniVLA`/`CogACT-Libero`, zero-proprio `C4c` for `π0.5`/`UniVLA`/`CogACT-Libero`/`INTACT-zero`), which are tagged `NC` and excluded from the `C4` denominator (`paper/main.tex` abbreviates single-view `C4` rows as `NC` in its compact overview). Leave-one-suite-out Kendall's $\tau_b$ rank stability is audited in [`rank_stability_audit.json`](experiments/shared/vla-diag-multimodel-and-pace/rank_stability_audit.json).

![Cross-Model Diagnostic Separation](experiments/shared/vla-diag-multimodel-and-pace/figure4_cross_model_diagnostic_separation.svg)

### Table 2: Stage 7 Physical Cadence (`Pace`) Paired Closed-Loop (`20 Hz`, `n = 39 × 4` Tracks / Model)

Under **Track C (`Pace-Budgeted 20 Hz`)**, MuJoCo advances `ceil(τ_infer / 50 ms)` physical control steps while policy inference runs on the GPU (`RTX 4090`). Remaining lookahead actions in the active chunk are consumed first; upon **Queue Starvation**, the controller executes the preregistered **Zero-Delta Hold / Brake** `[0, 0, 0, 0, 0, 0, g_prev]` ([`table2_stage7_pace_closed_loop.md`](experiments/shared/vla-diag-multimodel-and-pace/table2_stage7_pace_closed_loop.md)).

| Model | `n` | Lockstep SR | Synth `100ms` | Synth `250ms` | Pace-Budgeted SR (`20 Hz`) | `Δ Pace = Pace − Lockstep` (pp) | RTF | Latency P50 / P95 / Max (ms) | `>100ms` / `>250ms` | Obs Age (ms) | Queue Starv. | Recov. React (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | ---: | ---: | ---: |
| **OpenVLA-OFT** | 39 | `23.1%` | `41.0%` | `38.5%` | `41.0%` | `+17.9` | `0.24` | `120.4 / 123.9 / 150.4` | `100.0% / 0.0%` | `251.7` | `20.0%` | `294.7` |
| **π0.5** | 39 | **`74.4%`** | `74.4%` | `35.9%` | **`71.8%`** | **`-2.6`** | `0.30` | `103.3 / 112.2 / 130.7` | `91.6% / 0.0%` | `167.5` | `28.0%` | `200.4` |
| **UniVLA** | 39 | `35.9%` | `2.6%` | `0.0%` | **`2.6%`** | **`-33.3`** | `0.87` | `129.7 / 133.3 / 191.4` | `100.0% / 0.0%` | `93.2` | `66.7%` | `175.0` |
| **GR00T-N1.7-LIBERO** | 39 | `43.6%` | `46.2%` | `46.2%` | `35.9%` | `-7.7` | `0.23` | `104.4 / 169.4 / 1125.0` | `91.9% / 2.2%` | `245.6` | `20.7%` | `247.9` |
| **CogACT-Libero** | 39 | `59.0%` | `53.8%` | `56.4%` | `53.8%` | `-5.1` | `0.30` | `147.6 / 150.5 / 166.8` | `100.0% / 0.0%` | `271.3` | `20.7%` | `317.2` |
| **pi0-fast** | 39 | **`74.4%`** | `64.1%` | `59.0%` | **`25.6%`** | **`-48.7`** | `0.85` | `514.5 / 4579.8 / 5893.0` | `100.0% / 100.0%` | `721.6` | `59.4%` | `1239.7` |
| **SmolVLA** | 39 | `25.6%` | `30.8%` | `35.9%` | `35.9%` | `+10.3` | `0.36` | `268.6 / 274.5 / 294.9` | `100.0% / 100.0%` | `376.8` | `33.7%` | `559.9` |
| **INTACT-zero** | 39 | **`51.3%`** | `46.2%` | `56.4%` | **`51.3%`** | **`+0.0`** | `0.02` | `8.9 / 11.8 / 24.1` | `0.0% / 0.0%` | `183.5` | `0.0%` | `152.4` |

> **Observations in the original eight-policy cohort (not architecture effects):**
> 1. **Flow Matching vs. Autoregressive Tokenization under 20 Hz Cadence:** `π0.5` and `pi0-fast` tie on Stage 7 `Lockstep SR` (`74.4%`) and `C3 Recovery` (`66.2%`), and sit within `3 pp` on `Clean s=0` (`76.0%` vs. `79.0%`). Under 20 Hz real-time progression, `π0.5` (`P95 = 112.2 ms`) retains **`71.8% (-2.6 pp)`**, whereas `pi0-fast` (`P95 = 4,579.8 ms` from variable-length discrete token decoding) drops to **`25.6% (-48.7 pp)`**.
> 2. **Single-View Sensory Blind Spot:** `CogACT-Libero` achieves the highest `Clean s=0` (`81.0%`) and `C2 Language` (`63.7%`), yet collapses to `0.0% (0/40)` under localized external-camera target occlusion (`C4a_exo_target_occl`) with its single-view input; dual-view `INTACT-zero` leads `C4` (`52.5%`) with zero pace drop (`P50 = 8.9 ms`, `0.0%` queue starvation) while scoring `3.8%` on `C3` online recovery.
> 3. **Step-by-Step Replanning without Lookahead Buffer:** `UniVLA` (`H = 1`, `P50 = 129.7 ms > 50 ms`) incurs `66.7%` queue starvation and drops from `35.9%` to `2.6% (-33.3 pp)` despite zero `>250 ms` inference spikes.
> **Separate RUA evaluations.** [The pose agent](experiments/shared/codex-024-rua/README.md) ran two tracks on the 39 conditions. [An in-loop 8B supervisor](experiments/shared/codex-413-rua-live-takeover/README.md) made one decision per episode on a different takeover panel. Neither is a row in the native-policy table. [Receiver-side tests](experiments/shared/codex-499-rua-drawer-revocation/README.md) evaluate the interface, not the model.

![Stage 7 Physical Cadence Trade-off](experiments/shared/vla-diag-multimodel-and-pace/figure5_stage7_pace_tradeoff.svg)

---

## Known-Fault Blind Calibration

Before aggregating multi-model cards, VLA-Diag's attribution rules were calibrated against an isolated reference closed-loop controller injected with **9 single-mechanism/clean conditions** (`clean_normal`, `fixed_slot_preference`, `wrong_language_target_map`, `exo_camera_corruption`, `wrist_camera_corruption`, `proprio_offset_sensitivity`, `stale_queue_no_replan`, `premature_open_no_slip_recovery`, `decision_latency_stutter`), **3 dual-fault compound conditions**, and **withheld-probe abstention controls** (`3,380` physical rollouts; `52` anonymous blind subjects in `init_{1..4}` with SHA-256 commitment verified prior to unsealing; [`calibration_summary.json`](experiments/shared/vla-diag-known-fault-calibration/calibration_summary.json)):

| Blind Evaluation Subset | Metric | VLA-Diag `Diagnostic Card` | Endpoint-SR-Only Baseline (`s=0`) | Gain / Property |
| --- | --- | ---: | ---: | --- |
| **Single-Fault + Clean Control (`n = 36`, 9 classes × 4 seeds)** | Exact Match Accuracy | **`100.0%` (`36/36`)** | `11.11%` (`4/36`) | **`+88.89 pp`** |
| Single-Fault + Clean Control (`n = 36`) | 9-Class Macro-F1 | **`1.000`** | `0.022` | **`+0.978`** |
| Normal Negative Control (`clean_normal`, `n = 4`) | False Positive Rate (FPR) | **`0.0%` (`0/4`)** | `0.0%` (`0/4`) | `100%` specificity |
| **Compound Dual-Fault (`multi_fault`, `n = 12`, 3 pairs × 4 seeds)** | Exact Fault-Set Accuracy / Mean Jaccard | **`100.0%` (`12/12`) / `1.000`** | `0.0%` (`0/12`) / `0.000` | `0.0%` single-cause collapse |
| **Withheld-Probe Control (`withheld_probe`, `n = 4`)** | Honest Abstention Recall (`insufficient_evidence`) | **`100.0%` (`4/4`)** | `0.0%` (`100%` forced guess) | Zero over-attribution |
| **Pure-CPU Kinematic & Contact Spotcheck (`n = 40`)** | Subprocess Terminal & `first_grasp` Agreement | **`100.0%` (`40/40`)** | — | `0` discrepancies |

![Known-Fault Blind Calibration Confusion Matrix](experiments/shared/vla-diag-known-fault-calibration/figure3_blind_calibration_confusion.svg)

---

## Stage 8 13-Arm Intervention and Clean-Retention Audit

Stage 8 stress-tests whether diagnostic findings translate into targeted policy repairs on `SmolVLA` (trained strictly on `dev` tasks `0–2` under equal compute budgets, evaluated on unseen diagnostic tasks `libero_object[3..6]` via pure-CPU replay plus 4-suite `185`-episode clean retention across all 37 unsealed tasks). All **13 arms** are reported without cherry-picking in [`table3_stage8_13arm_full.md`](experiments/shared/vla-diag-stage8-13arm-audit/table3_stage8_13arm_full.md) and [`stage8_13arm_unified_audit.json`](experiments/shared/vla-diag-stage8-13arm-audit/stage8_13arm_unified_audit.json):

- **Joint Dual-Gate Boundary (`0 / 13` Pass):** Zero of the 13 arms simultaneously pass both unseen diagnostic repair and the 4-suite clean-retention gate (`≥ 146/185 = 78.9%` and `≤ 5.0 pp` drop vs. `R0_ctrl`).
- **Selective Stage Repair on Unseen Tasks (`Core-48`):** On-manifold bootstrap `onmanifold_drop_12p5` raises unseen `E1` approach-handover strict completion from `17/48` (`Base_smol`) / `25/48` (`R0_ctrl`) to **`32/48`** (`strict20 = 39/39`) and cuts `E4-static` collateral contact (`other_run3`) from `17/48` down to **`2/48` (`-88%`)**; scripted drop recovery `R3_drop_recov` doubles `E4-static` re-grasp/strict completion (`13/48 → 30/48` re-grasp, `9/48 → 19/48` strict).
- **Clean-Retention vs. Plasticity Trade-Off:** Freezing the VLM and fine-tuning only the `99.85M` Flow Matching Action Expert (`C4_joint_expert_12p5`) passes clean retention (`147/185 = 79.46%`, `-3.24 pp` vs. `R0_ctrl`). The observed drops under other training recipes do not isolate a data or architecture cause.
- **Separate Stage 8B follow-up:** The [four prefix-anchored arms](experiments/shared/stage8b-prefix-complete/README.md) completed training. All four missed the necessary clean criterion across 740 clean evaluations. Only 896 of 1,024 diagnostic slots were evaluated; 128 remain withheld. The formal gate is `null`, not a four-arm extension of the 13-arm result. No Stage 9 result is claimed.

---

## CPU-Only Claim and Reproducibility Verification

The checks below cover the archived manuscript claims. They do not reproduce raw physics or certify later development panels. For the ten-policy release and the separate RUA checks, see [the public evidence map](experiments/shared/codex-500-public-evidence-map/README.md).

```bash
# 1. Verify all machine-backed paper claims (P0-1 through P0-9) against committed artifacts
python scripts/verify_paper_claims_and_repro.py

# 2. Run paper claim audit & anonymous reproduction package tests
python -m unittest tests.test_paper_claims_and_repro tests.test_anonymous_repro_package -v

# 3. Run all VLA-Diag core verifier, blind calibration, Pace engine, and Stage 8 audit unit tests
python -m unittest discover -s experiments/shared/vla-diag-four-suite-core-probes -p "test_*.py" -v
python -m unittest discover -s experiments/shared/vla-diag-known-fault-calibration -p "test_*.py" -v
python -m unittest discover -s experiments/shared/vla-diag-multimodel-and-pace -p "test_*.py" -v
python -m unittest discover -s experiments/shared/vla-diag-stage8-13arm-audit -p "test_*.py" -v

# 4. Build the artifact-first anonymous reproduction archive
python scripts/build_anonymous_repro_package.py --zip artifacts/vla_diag_anonymous_repro_v1.zip
```

See [`paper/README.md`](paper/README.md) and [`paper/main.tex`](paper/main.tex) for the artifact-bound manuscript draft and explicit claim-to-artifact status (`artifacts/paper_claim_audit.json`).

---

## Installation

Use Python 3.10 and a dedicated virtual environment. Clone this repository instead of keeping multiple editable LIBERO installations in the same environment:

```bash
git clone https://github.com/Cqhddyb/LIBERO-MOR.git
cd LIBERO-MOR
python3.10 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[analysis,test]'
```

Manifest generation, claim verification, dry-run planning, and result analysis are CPU-only. For closed-loop MuJoCo simulation rollouts on Linux with NVIDIA GPUs, install a PyTorch build matching your CUDA driver followed by the pinned simulator stack (`robosuite 1.4.1`, `MuJoCo 3.4.0`) in [`requirements-sim.txt`](requirements-sim.txt):

```bash
# Install PyTorch appropriate for your CUDA/driver first, then:
python -m pip install -r requirements-sim.txt
```

Do not assume a single Python environment can satisfy every upstream VLA model's `torch` / `jax` / `transformers` dependencies; run heterogeneous policies in their dedicated upstream virtual environments via VLA-Diag's isolated IPC worker (`policy_ipc_worker.py`) or `benchmark_plugins/`.

Download `assets.zip` from the [LIBERO-Plus asset repository](https://huggingface.co/datasets/Sylvest/LIBERO-plus/tree/main) and extract it under `libero/libero/` (creating `libero/libero/assets/`), or point to an existing asset directory:

```bash
export LIBERO_CONFIG_PATH="$PWD/.cache/libero"
export MPLCONFIGDIR="$PWD/.cache/matplotlib"
export TMPDIR="$PWD/.tmp"
mkdir -p "$TMPDIR"
python scripts/configure_libero.py --assets /path/to/LIBERO-plus/assets --check-assets
```

For CPU-only manifest generation and unit tests without scene assets, omit `--assets` and `--check-assets`:

```bash
export LIBERO_CONFIG_PATH="$PWD/.cache/libero"
export MPLCONFIGDIR="$PWD/.cache/matplotlib"
export TMPDIR="$PWD/.tmp"
mkdir -p "$TMPDIR"
python scripts/configure_libero.py
python -m pytest -q
```

See [installation details](docs/installation.md) and [model integration](docs/models.md) for environment setup.

---

## LIBERO-MOR v1 Multimodal Robustness Protocol (`13,400` Episodes)

Alongside VLA-Diag `v2.0`, this repository preserves the complete frozen **LIBERO-MOR `v1.0`** broadband perturbation benchmark (`benchmark_manifest.json`, SHA-256 `2b1caa800b6fd9fd6420fad15b0eef1a000919dd365327b8313ac53ba4ef2d89`): **13,200 perturbed episodes + 200 paired clean episodes = 13,400 unique episodes per model** across the 40 original LIBERO tasks, 22 perturbations, 3 severities (`Easy`, `Medium`, `Hard`), and 5 seeds.

### Tasks, Severities, and Perturbation Inventory

| Modality (Perturbed Episodes) | Perturbation ID | Easy / Medium / Hard |
| --- | --- | --- |
| Vision (`6,000`) | `gaussian_noise` | Normalized pixel σ: `0.01 / 0.03 / 0.05` |
| Vision | `motion_blur` | Directional kernel: `5 / 9 / 15` px |
| Vision | `defocus_blur` | Gaussian σ: `0.5 / 1.7 / 4.0` px |
| Vision | `compression` | JPEG quality: `90 / 50 / 20` |
| Vision | `brightness` | Light-intensity deviation: `0.10 / 0.40 / 0.75` |
| Vision | `shadow` | Light factors: `0.90 / 0.64 / 0.34` (with ambient/direction shift) |
| Vision | `splash` | Target image coverage: `0.05 / 0.17 / 0.36` |
| Vision | `occlusion` | Target image coverage: `0.10 / 0.20 / 0.40` |
| Vision | `camera_shake` | Static episode camera shift σ: `0.002 / 0.008 / 0.024` m; rot: `0.7 / 2.8 / 8.4°` |
| Vision | `camera_pose_shift` | Translation bounds: `0.01 / 0.03 / 0.05` m; rot: `5 / 10 / 15°` |
| Language (`2,400`) | `paraphrase` | Synonym probability: `0.20 / 0.50 / 0.85` |
| Language | `ambiguous_instruction` | Nominal attribute/relation removal: `0.25 / 0.60 / 0.92` |
| Language | `distractor_instruction` | Additional clauses: `1 / 2 / 3` |
| Language | `typo` | Character corruption probability: `0.03 / 0.10 / 0.24` |
| Proprioception (`1,800`) | `joint_state_noise` | Initial joint-position disturbance σ: `0.01 / 0.03 / 0.05` rad |
| Proprioception | `eef_pose_noise` | Nominal initial pose disturbance σ: `0.01 / 0.03 / 0.05` m; rot: `5 / 10 / 15°` |
| Proprioception | `missing_proprioception` | Drop probability / replacement: `0.10/hold`, `0.50/zero`, `1.00/zero` |
| Action (`1,800`) | `action_execution_noise` | Normalized action σ: `0.01 / 0.05 / 0.10` |
| Action | `action_delay` | Delay: `1 / 3 / 5` control steps |
| Action | `action_dropout` | Zero-action probability: `0.05 / 0.10 / 0.20` |
| Environment (`1,200`) | `object_dynamics` | Mass/friction scale ranges: `[0.80,1.25] / [0.67,1.50] / [0.50,2.00]` |
| Environment | `distractor_object` | Added objects: `1 / 3 / 5` |

Exact distributions and implementation qualifications (e.g., episode-init `qpos`/`qvel` disturbances for `v1` joint/EEF noise vs. observation-only `+6 cm` sensor offset in VLA-Diag `C4c`, sensor-boundary masks for `occlusion`/`splash`, and heuristic text transforms) are documented in [`docs/protocol.md`](docs/protocol.md), [`multimodal_manifest.py`](libero/libero/benchmark/multimodal_manifest.py), and [`multimodal_perturbations.py`](libero/libero/envs/multimodal_perturbations.py).

### Quick Start for the Frozen `v1` Evaluator

1. **Regenerate and verify the frozen `v1` manifest (CPU-only):**
   ```bash
   python scripts/generate_benchmark_manifest.py \
     --config configs/benchmark/full.yaml \
     --output outputs/benchmark_manifest.json --verify-reproducibility
   sha256sum benchmark_manifest.json outputs/benchmark_manifest.json
   # Both must equal: 2b1caa800b6fd9fd6420fad15b0eef1a000919dd365327b8313ac53ba4ef2d89
   ```

2. **Inspect a dry-run evaluation plan and run a headless mock smoke check:**
   ```bash
   python scripts/evaluate_vla.py --policy mock --condition paired --max-episodes 5 --dry-run

   CUDA_VISIBLE_DEVICES=0 python scripts/run_headless.py --backend auto --gpu 0 \
     --python "$(command -v python)" -- \
     scripts/evaluate_vla.py --policy mock --condition paired \
     --max-episodes 5 --max-steps 10 --fail-fast-infrastructure \
     --output results/mock_smoke.jsonl

   python scripts/analyze_paired_results.py \
     --clean-results results/mock_smoke.jsonl \
     --perturbed-results results/mock_smoke.jsonl \
     --output-dir outputs/mock_analysis
   ```

3. **Evaluate a real policy checkpoint (example: OpenVLA-OFT clean smoke & calibration subset):**
   ```bash
   export OPENVLA_OFT_ROOT=/path/to/openvla-oft
   export MOR_OFT_CHECKPOINT=/path/to/oft-libero-checkpoint

   CUDA_VISIBLE_DEVICES=0 python scripts/run_headless.py --backend auto --gpu 0 -- \
     scripts/evaluate_vla.py \
     --manifest benchmark_manifest.json \
     --policy openvla_oft --policy-name OpenVLA-OFT \
     --checkpoint "$MOR_OFT_CHECKPOINT" \
     --policy-kwargs '{"device":"cuda:0","num_open_loop_steps":8}' \
     --suites libero_spatial --condition clean \
     --perturbations gaussian_noise --severities easy --seed-indices 0 \
     --selection prefix --max-episodes 5 --max-steps 0 \
     --camera-height 128 --camera-width 128 \
     --fail-fast-infrastructure --diagnostic-dir outputs/oft_clean_diagnostics \
     --output results/oft_clean_smoke.jsonl
   ```

   See [`docs/models.md`](docs/models.md) and [`docs/validation.md`](docs/validation.md) for full 4-suite sharded execution (`--num-shards N --shard-index I`), deterministic calibration subsets (`scripts/generate_calibration_subset.py`), and paired robustness metrics (`SR_clean`, `SR_perturbed`, `ΔSR = SR_perturbed − SR_clean`, and `RR = SR_perturbed / SR_clean`).

---

## Adding a Custom Policy

Implement [`VLAPolicy`](libero/libero/benchmark/vla_policy.py) for `scripts/evaluate_vla.py` or register an isolated worker backend in [`policy_ipc_worker.py`](experiments/shared/vla-diag-multimodel-and-pace/policy_ipc_worker.py) for VLA-Diag `Core-560` and Stage 7 `Pace` evaluation:

```python
from libero.libero.benchmark.vla_policy import VLAPolicy


class MyPolicy(VLAPolicy):
    name = "my-policy"

    def reset(self):
        # Clear temporal history and any queued action chunk.
        raise NotImplementedError

    def predict(self, observation, language_instruction, robot_state):
        # Consume only white-listed policy-visible inputs and return a finite (7,) float32 action:
        # normalized delta position (3), normalized delta axis-angle (3), gripper (-1 open, +1 close).
        raise NotImplementedError
```

Expose a factory `my_package:make_policy` and evaluate via `--policy external --policy-target my_package:make_policy`. Always verify Gate 0.3 reset determinism and disclose non-consumed modalities (`NC`) in [`artifacts/model_io_contracts.json`](artifacts/model_io_contracts.json) before running cross-model comparisons.

---

## Repository Structure

```text
LIBERO-MOR/
├── EXPERIMENT_PLAN.md               # VLA-Diag v1.0 benchmark architecture, P0/P1 scope & governance
├── FRAMEWORK_V2_SPEC.md             # Formal v2.0 framework & verifier specification
├── BENCHMARK_V2_1_CAPABILITY_SPEC.md# C1–C5 capability taxonomy & probe definitions
├── LAYER3_ATTRIBUTION_SPEC.md       # White-box / representation attribution specification
├── benchmark_manifest.json          # Frozen LIBERO-MOR v1 13,200-variant specification
├── artifacts/
│   ├── model_io_contracts.json      # Per-model modality, chunking, and checkpoint contracts
│   ├── layer0_gate_report.json      # Layer-0 simulator & determinism gate report
│   └── paper_claim_audit.json       # Machine-verified P0-1..P0-9 claim-to-artifact audit output
├── experiments/shared/
│   ├── ROADMAP.md                   # Stage-by-stage research progression & verification log
│   ├── vla-diag-four-suite-core-probes/   # Core-560 manifest, C1–C5 probes, verifier & Diagnostic Card engine
│   ├── vla-diag-known-fault-calibration/  # Commitment-before-unseal 9-class + multi-fault blind calibration
│   ├── vla-diag-multimodel-and-pace/      # Isolated IPC worker, 8-model cards, Table 1/2 & 20 Hz Pace engine
│   ├── vla-diag-stage8-13arm-audit/       # Complete 13-arm Stage 8 intervention & clean-retention audit
│   └── codex-* / claude-* / gemini-*      # Preregistered stage logs and public summary artifacts
├── paper/                           # Artifact-bound VLA-Diag LaTeX working draft (main.tex)
├── libero/libero/                   # Simulator wrappers, BDDL tasks, saved initial states & adapters
├── benchmark_plugins/               # Isolated external policy workers (AVA-VLA, TBD-VLA, Octo)
├── scripts/                         # Claim audit, anonymous repro packager, manifest & eval CLIs
├── tests/                           # CPU contract, reproducibility, and paper-claim audit tests
└── docs/                            # Installation, model integration, protocol, assets & provenance
```

Generated `results/`, `outputs/`, model checkpoints, raw videos, and simulator caches are excluded from version control.

---

## Acknowledgements and Provenance

This project builds on [LIBERO](https://github.com/Lifelong-Robot-Learning/LIBERO) and [LIBERO-Plus](https://github.com/sylvestf/LIBERO-plus). See [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md), [`docs/release_provenance.md`](docs/release_provenance.md), and [`docs/validation.md`](docs/validation.md) for upstream attributions and license terms.
