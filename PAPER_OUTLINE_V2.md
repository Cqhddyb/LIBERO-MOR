# VLA-Diag (v2.0) — Paper Structure Outline & Claim-to-Evidence Blueprint

> **Companion to**: [FRAMEWORK_V2_SPEC.md](FRAMEWORK_V2_SPEC.md) (frozen v2.0 technical contract).  
> **Official Name & Working Title**: **`VLA-Diag`** — *VLA-Diag: Cross-Environment Causal Diagnosis and Root-Cause Attribution for Vision-Language-Action Models*  
> **Locked Target Venue**: **NeurIPS 2027 Datasets & Benchmarks** (strict **9.00-page** main body + unlimited appendix; ~May 2027 submission).  
> **Locked Primary Narrative Pillars**: (1) **Layer 3 Causal Intervention & White-Box Attribution** (`Sec 6`, **2.15p + Figs 4–5 + Table 4**) and (2) **12-Model Architectural Pair Insights** (`Sec 5`, **2.05p + Table 1 + Figs 2–3**), jointly accounting for **4.20 pages (47%)** and **4 of 5 main-body figures**, anchored by tight **Layer 0 Hygiene Gates** (`Sec 3`, 0.70p) and **Layer 2 RoboTwin 2.0 Verification** (`Sec 5.3`).  
> **Zero-Fabrication Rule**: All empirical values below use explicit `[TBD: artifact_key]` bindings populated exclusively by `scripts/build_paper_artifacts.py` from verified Manifest v2 JSONL/JSON artifacts.

---

## 0. Ready-to-Edit Prototype Abstract (English, ~215 words)

> Vision-language-action (VLA) policies spanning continuous regression, flow matching, autoregressive action tokenization, diffusion, latent actions, embodied reasoning, and world models all achieve high nominal success on tabletop manipulation—yet exhibit sharply divergent, poorly understood failure modes under deployment perturbations. Existing robustness benchmarks report static, single-simulator scores that conflate **measurement artifacts**, **simulator/adapter overfitting**, **zero-training interface defects (Type A)**, **training data coverage gaps (Type B)**, **out-of-distribution (OOD) generalization bottlenecks (Type C)**, and **representation or control-loop architectural bottlenecks (Type D)**. We introduce **VLA-Diag**, a four-layer causal diagnosis and root-cause attribution benchmark evaluating **12 heterogeneous VLA families**—embedding five controlled architectural and robust-training pairs—across two contrasting simulation regimes (single-arm MuJoCo LIBERO and bimanual SAPIEN **RoboTwin 2.0**). First, **Layer 0** enforces mandatory protocol-hygiene hard gates (zero-strength equivalence, VLM+human goal-identifiability auditing, and single-factor deconfounding), eliminating a silent `[TBD: l0_bug_drop_pp]` pp physics-wrapper defect and operator confounders prior to evaluation. Second, **Layer 1** fingerprints all 12 families across 18 orthogonal operators with task-clustered paired confidence intervals and unified-vs-native horizon audits, while **Layer 2** verifies embodiment invariance on RoboTwin 2.0 to filter single-environment false positives (`[TBD: l2_fp_rate]%`). Third, **Layer 3** routes verified intrinsic failures through a falsifiable intervention and white-box attribution funnel—combining zero-training controls, matched-budget LoRA vs. clean-only fine-tuning, three-axis OOD extrapolation, and layer-wise CKA, linear-probe, and cross-modal attention dissection—pinpointing *why* each VLA paradigm fails and *how* to fix it.

---

## 1. Main Text Page Budget & Section-by-Section Outline (Exact 9.00 Pages — NeurIPS 2027 D&B)

*Preserves the 7-section, 5-figure, 5-table, 10-appendix architecture while shifting +0.95 pages and 2 full main-body figure slots directly onto **12-Model Architectural Pair Insights** and **Layer 3 Causal & White-Box Attribution**.*

| Section | Title | Target Pages | Core Job in Narrative | Anchoring Visuals / Tables |
| :--- | :--- | :---: | :--- | :--- |
| **Header** | Title + Abstract | 0.40 | Lead with architectural divergence across 12 VLA paradigms & causal/white-box attribution. | — |
| **Sec 1** | Introduction | 1.15 | Frame the Attribution Paradox across VLA paradigms, summarize rigor motivation concisely, show Teaser Funnel, state 4 crisp contributions. | **Fig 1** (Teaser: 4-Layer `VLA-Diag` Causal Attribution Funnel) |
| **Sec 2** | Related Work & Positioning | 0.65 | Contrast cleanly against `RoBustVLA`, `LIBERO-Plus/Pro/VPro`, `SIMPLER`, `RoboTwin 2.0`; neutralize incrementalism critique. | **Table 0** (Benchmark Capability Matrix, 8 objective axes) |
| **Sec 3** | Layer 0: Protocol Hygiene Hard Gates | 0.70 | Establish Gates 0.1–0.4 crisply; present buried-box & language/proprio audit concisely in Table 2 (full forensic plot in App A.3). | **Table 2** (Layer 0 Hard Gates & Forensic Audit Summary) |
| **Sec 4** | The `VLA-Diag` Framework (Layers 1–3) | 1.35 | Formalize 18+4 orthogonal operator design, 12-model causal pairs & I/O contracts, Dual-Track + Paired CI, RoboTwin 2.0 `CETI` Class I–III, and Layer 3A–3D equations/thresholds. | **Table 3** (12-Model Matrix, 5 Built-In Causal Pairs & I/O Contracts) |
| **Sec 5** | **Results I: 12-Model Architectural Fingerprints & Cross-Env Verification** | **2.05** | **Pillar 1 Showcase**: Main 4D Diagnostic Card, deep mechanistic analysis of all 5 built-in architectural/robust-training pairs, Matched `RoBustVLA` slice, and LIBERO↔RoboTwin 2.0 transfer verification. | **Table 1** (4D Diagnostic Card) · **Fig 2** (12×18 Heatmap + 5-Pair Contrast Strip) · **Fig 3** (LIBERO↔RoboTwin Transfer Quadrants) |
| **Sec 6** | **Results II: Layer 3 Causal Intervention & White-Box Attribution** | **2.15** | **Pillar 2 Showcase**: Stage 3A engineering isolations & language examples, Stage 3B/3C `R_ID → R_OOD` repairability & 3-axis OOD generalization vs Clean-Only controls, Stage 3D layer-wise CKA/linear-probe/attention dissection. | **Table 4** (Stage 3A Lang Examples & 4-Way Micro-Controls) · **Fig 4** (3A–3C Causal Repairability Landscape) · **Fig 5** (3D White-Box Layer Drift & Attention Attribution) |
| **Sec 7** | Architecture-Specific Prescriptions, Limitations & Conclusion | 0.55 | Synthesize concrete design prescriptions by failure type (A/B/C/D) & paradigm; state scope boundaries and release artifacts. | *(Inline 4-item synthesis matrix)* |
| **Total** | **Main Body (NeurIPS 2027 D&B)** | **9.00** | **47% of main text (4.20p) + Figs 2, 4, 5 dedicated to the two core pillars.** | **5 Figures + 5 Tables** (main body) |

---

### Section 1: Introduction (~1.15 pages)
- **Para 1 — Divergent Failures Across Modern VLA Architectures**: Contemporary VLAs span fundamentally distinct inductive biases—parallel continuous regression (`OpenVLA-OFT`), flow matching (`pi0.5`, `GR00T-N1.7`, `SmolVLA`), discrete FAST autoregressive action tokens (`pi0-fast`), diffusion & temporal block diffusion (`CogACT`, `TBD-VLA`), task-centric latent actions (`UniVLA`), active visual history (`AVA-VLA`), explicit embodied reasoning (`MolmoAct2`), multi-consistency robust training (`RoVLA`), and search-free JEPA world models (`INTACT-zero`). Although all reach high clean task success, they exhibit drastically different collapse signatures under deployment perturbations—yet existing static benchmarks (`RoBustVLA`, `LIBERO-Plus`, `LIBERO-Pro`, `LIBERO-VPro`) cannot explain *why* each architecture breaks or *what* actually fixes it.
- **Para 2 — The Attribution Paradox & Prerequisites for Trustworthy Diagnosis**: Explain why attributing failures to architectures requires clearing two confounders first: **(i) pipeline hygiene** (briefly citing our Layer 0 audit uncovering a silent `[TBD: l0_bug_drop_pp]` pp MuJoCo buried-box bug and operator confounders that falsely penalize even vision-only negative controls), and **(ii) single-simulator overfitting** (requiring cross-embodiment verification before attributing any LIBERO drop to a policy's architecture).
- **Para 3 — Introducing `VLA-Diag` (Fig 1 Teaser)**: Present the four-layer causal framework (**Layer 0 Hygiene Gates → Layer 1 12-Model Architectural Screening → Layer 2 RoboTwin 2.0 Invariance Filter → Layer 3 Falsifiable Intervention & White-Box Attribution Funnel**), visually tracing 4 contrasting architectural failures into Types A, B, C, and D.
- **Para 4 — Four Core Contributions (Weighted Toward Pillars 1 & 2)**:
  1. **12-Model Multi-Paradigm Architectural Study with 5 Built-In Causal Pairs (Layer 1)**: Standardized 18-operator orthogonal fingerprinting (with 4 visual operators reserved as held-out OOD transfer probes), paired task-clustered 95% CIs, Dual-Track horizon audits, and direct within-family mechanism contrasts (`pi0.5` vs `pi0-fast`, `GR00T-N1.7` vs `RoVLA`, `MolmoAct2`, `SmolVLA`, `INTACT-zero`).
  2. **Falsifiable Causal Intervention & White-Box Attribution Funnel (Layer 3)**: Four-stage attribution separating `[Type A]` zero-training engineering defects, `[Type B]` data coverage gaps, `[Type C]` OOD patch memorization (via matched-budget Clean-Only SFT controls & 3-axis held-out OOD transfer), and `[Type D]` internal representation/attention bottlenecks (via Vision Encoder → VLM Fusion → Action Head CKA, linear probes, and cross-modal attention hijacking).
  3. **Cross-Environment Invariance Verification (Layer 2)**: Simulator-agnostic perturbation middleware bridging single-arm MuJoCo LIBERO and bimanual SAPIEN **RoboTwin 2.0**, introducing **`CETI`** and quantifying the **LIBERO Diagnostic False-Positive Rate** (`[TBD: l2_fp_rate]%`).
  4. **Mandatory Protocol-Hygiene Hard Gates & 4D Diagnostic Card (Layer 0 + Benchmark Release)**: Verifiable zero-strength ($s=0$), VLM+human goal-identifiability, and single-factor deconfounding gates preventing pipeline-artifact misattribution, packaged with an immutable Manifest v2 and fully automated LaTeX/CI reproducibility suite.

---

### Section 2: Related Work & Positioning (~0.65 pages)
- **2.1 Architectural Diversity in Vision-Language-Action Policies**: Crisp taxonomy aligning literature to the exact 5 built-in comparison axes in `VLA-Diag` (action-head paradigm, robust-training regularization, explicit embodied reasoning, compact VLM scaling, and world-model latent dynamics).
- **2.2 Robustness Evaluation & Mechanistic Diagnostics**: Contrast against `RoBustVLA` (Guo et al., ICLR 2026), `LIBERO-Plus` (Fei et al., CVPR 2026), `LIBERO-Pro`, `LIBERO-VPro`, `SIMPLER`, `The Colosseum`, `RoboTwin 2.0`, and `VLA-Arena`.
- **Table 0 (Compact 8-Axis Capability Matrix)**:

| Benchmark | Balanced 5-Dom Ops | Zero-Strength Gate ($s=0$) | Goal Identifiability Audit | Task-Clustered Paired CI | Cross-Simulator Invariance | Controlled Repairability (`R_ID→R_OOD`) | White-Box Layer Attribution | Within-Family / Robust-Training Pairs |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `LIBERO-Pro` / `VPro` | ✗ (Focused) | ✗ | Partial | ✗ | ✗ | ✗ | ✗ | ✗ |
| `LIBERO-Plus` (CVPR'26) | Partial | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| `RoBustVLA` (ICLR'26) | 4 Mod (17 ops) | ✗ | ✗ | ✗ | ✗ | Training method only | ✗ | ✗ |
| `SIMPLER` / `Colosseum` | Env/Vis | ✗ | N/A | ✗ | Sim-Real / Single | ✗ | ✗ | ✗ |
| **`VLA-Diag` (Ours)** | **✓ (18+4 ops)** | **✓ (Hard Gate)** | **✓ (VLM+Human $\kappa\ge 0.85$)** | **✓ (Suite-Stratified)** | **✓ (LIBERO↔RoboTwin 2.0)** | **✓ (3A–3C w/ Clean Ctrl)** | **✓ (CKA/Probe/Attn)** | **✓ (5 Built-In Pairs)** |

---

### Section 3: Layer 0 — Protocol Hygiene Hard Gates (~0.70 pages, Tight & Bulletproof)
*Compact, high-impact rigor section: disarms every `PGxg`/`yuPs`/`1GTp` Soundness objection in under 0.7 pages without stealing main-body space from Sections 5–6.*

- **3.1 Forensic Motivation (Compact Synthesis)**: Summarize why unaudited closed-loop perturbation pipelines corrupt diagnosis—citing our audit finding where `benchmark_distractor_pool=5` buried unused collision boxes at `[0, 0, -1.0]` inside the MuJoCo floor plane (causing `-27.3 / -25.3 pp` flat drops even on vision-only negative controls `CogACT` and `UniVLA` under observation-only `missing_proprioception`, while causing `distractor_object` scores to rebound monotonically as `k = 5 → 0`), alongside language (`paraphrase` `"bowl/plate→dish"`, `ambiguous` 50% truncation, `distractor` `.?` anomaly), dead proprio sensor-noise code, and sticky-zero buffers. *(Full visual before/after proof in **Appendix A.3, Fig A.1**.)*
- **3.2 Four Mandatory Pre-Flight Hard Gates (`Table 2`)**:
  - **Table 2** summarizes Gate 0.1 (**Zero-Strength Equivalence** $s=0$ on both LIBERO & RoboTwin 2.0, exact identity $|\Delta\text{SR}|=0.00\text{ pp}$), Gate 0.2 (**Semantic & Goal Identifiability** — entity-disjoint `paraphrase`, rewritten `ambiguous_instruction` audited by VLM+Human $\kappa \ge 0.85$ split into $|G_{\text{valid}}|=1$ vs multi-valid union $|G_{\text{valid}}|>1$), Gate 0.3 (**Single-Factor Deconfounding & Model I/O Contracts** — pure observation-side proprio ops vs reset-side `initial_pose_shift`, verified `NC` Vision-Only negative controls), and Gate 0.4 (**Immutable Manifest v2 SHA-256**, 0 legacy hash rows, unified suite-matched `TASK_MAX_STEPS = {220, 280, 300, 520}`, single-source-of-truth CI).

---

### Section 4: The `VLA-Diag` Framework — Screening, Invariance & Attribution (~1.35 pages)
- **4.1 Layer 1: Orthogonal 18+4 Operator Design, 12-Model Causal Pairs & Dual-Track Stats**:
  - **Compact Operator Summary (Inline Prose + Appendix A.2 Full Table)**: 18 orthogonal core operators across 5 balanced domains (Vision 5: `gaussian_noise`, `motion_blur`, `illumination_shift`, `occlusion`, `camera_pose_shift`; Language 4: `paraphrase`, `ambiguous_instruction`, `distractor_instruction`, `typo`; Proprio 3: `proprio_sensor_noise`, `proprio_dropout_hold`, `proprio_dropout_zero`; Action 3: `action_execution_noise`, `action_delay`, `action_dropout`; Env/State 3: `initial_pose_shift`, `object_dynamics`, `distractor_object`) + **4 repurposed v1 visual operators** (`defocus_blur`, `compression`, `splash`, `camera_shake_dynamic`) serving as the unbiased **Layer 3C Held-Out Cross-Operator OOD Pool**.
  - **Table 3 (12-Model Matrix, 5 Built-In Causal Comparison Pairs & I/O Contracts)**: Compact table listing all 12 models, paradigm, native chunk/replan horizon, proprio consumption (`NC` flag for `CogACT-Libero`, `UniVLA`), `tokenizer_max_length`, and exact role in the **5 built-in causal pairs** (`pi0.5` vs `pi0-fast`, `GR00T-N1.7` vs `RoVLA`, `MolmoAct2-LIBERO`, `SmolVLA`, `INTACT-zero` `junhanpro` @ `6bed47a`).
  - **Dual-Track & Statistical Rigor**: Track 1 Primary (`40 × 18 × 3 × 10 seeds`, suite-matched caps + native replan) + Track 2 Control (`replan_horizon=8` on 7 control/interface-sensitive ops). Define 5-domain equal-weight **`Macro-RR`**, **`Worst-Dom / Tail-10% Op RR`**, **Suite-Stratified Task-Clustered Paired Bootstrap 95% CI** ($B=10{,}000$, Holm-Bonferroni), and **Dirichlet / Slice Kendall's $\tau$ Rank-Stability Audit**.
- **4.2 Layer 2: Cross-Environment Invariance (`RoboTwin 2.0`)**:
  - Simulator-agnostic middleware with physically/information-theoretically matched severity scales across single-arm MuJoCo LIBERO and bimanual SAPIEN RoboTwin 2.0 (`6–8` tasks × `10` seeds × `6–8` top failures × `5–6` intersection models with Clean SR $\ge 50\%$, including paired `pi0.5`/`pi0-fast`, `GR00T-N1.7`/`RoVLA`, `INTACT-zero`, `OpenVLA-OFT`).
  - Formal equations for $\bar{D}_e(m,p)$, $\rho_{\text{transfer}}(m,p)$, **`CETI(m)`**, $r_{\text{curve}}$, and **Class I (Intrinsic)** / **Class II (Env/Adapter Artifact)** / **Class III (Embodiment-Amplified)** criteria (continuous scores always reported + Appendix A.8 threshold sensitivity audit).
- **4.3 Layer 3: Falsifiable Four-Stage Intervention & White-Box Attribution Funnel**:
  - Concise formal definitions of **Stage 3A** ($R_{\text{eng}} \ge 0.70 \Rightarrow$ `[Type A]`), **Stage 3B** ($R_{\text{ID}}$, $\Delta_{\text{clean}}$, $\Delta_{\text{cross}}$ referenced against **Matched-Budget Clean-Only Continued-SFT Controls** $\text{SR}_{\text{ctrl}}$), **Stage 3C** (3-axis held-out $R_{\text{OOD}}$: Severity `S1/S2→S3`, Cross-Operator via the 4 visual + language pairs, and Cross-Suite `3 suites → held-out 4th suite`, separating `[Type B]` Data Coverage Gap vs `[Type C]` OOD Patch Memorization), and **Stage 3D** (3-cutpoint Vision Encoder → VLM Fusion → Action Head CKA & linear probing, distractor cross-attention hijacking ratio, paired-architecture triangulation, plus targeted full-parameter fine-tuning capacity check for flagship `[Type D]` verdicts; explicit `[Mixed / Partial]` boundary zone).

---

### Section 5: Empirical Results I — 12-Model Architectural Fingerprints & Cross-Env Verification (~2.05 pages — Pillar 1 Showcase)
- **5.1 The 4D Diagnostic Card (`Table 1`, Full-Width Anchor)**:
  - Present **Table 1**: `Clean SR (±95% CI)` · 5-Domain `Macro-RR (±95% CI)` · `Worst-Dom / Tail-10%` · 5-Domain breakdown (with `NC` badges) · `L2 CETI (Class I / Trig)` · `L3 Repair (R_ID → R_OOD)` · `Dominant Root Cause (A/B/C/D)`.
  - Establish statistically verified clean-vs-robustness rank inversions and catastrophic tail vulnerabilities obscured by clean SR.
- **5.2 Deep Architectural Pair Insights Across 12 VLA Families (`Fig 2`, ~0.95p Dedicated Deep Dive)**:
  - Walk systematically through all **5 built-in causal mechanism pairs** visualized in **Fig 2 (Panel A: 12×18 Heatmap + Panel B: 5-Pair Mechanism Contrast Strip)**:
    1. **Action-Head Representation (`pi0.5` vs `pi0-fast`)**: Holding the OpenPI family fixed, quantify how continuous Flow Matching vs discrete FAST AR tokens trade off robustness under high-frequency visual degradation (`motion_blur`), control latency (`action_delay`), and geometric state perturbations (`proprio`/`initial_pose_shift`).
    2. **Multi-Consistency Robust Training (`GR00T-N1.7-LIBERO` vs `RoVLA`)**: Quantify *exactly* which domains and severity regimes benefit from IC/EC/OC consistency + PGD adversarial training—and critically, which failure modes (e.g., `action_delay`, severe `occlusion`, or `distractor_instruction`) remain stubbornly resistant even to state-of-the-art robust training.
    3. **Explicit Embodied Reasoning (`MolmoAct2-LIBERO`)**: Test whether Molmo2-ER spatial reasoning + 36L flow-matching expert translates into measurable resilience under 3D viewpoint shift (`camera_pose_shift`), partial visibility (`occlusion`), and under-specified language (`ambiguous_instruction` $|G|=1$).
    4. **Model Scale & Tokenizer Bottlenecks (`SmolVLA`)**: Quantify compact 450M-scale degradation slopes across vision/language/control and isolate the `tokenizer_max_length=48` failure cliff under multi-clause instructions.
    5. **World-Model Paradigm (`INTACT-zero` `junhanpro` @ `6bed47a`) vs VLM-Backbone VLAs & Latent/Block-Diffusion Models (`UniVLA`, `TBD-VLA`, `AVA-VLA`, `CogACT`, `OpenVLA-OFT`)**: Compare JEPA intention-action latent dynamics against task-centric latent actions (`UniVLA` blur fragility), temporal block diffusion (`TBD-VLA` blur/delay resilience vs proprio collapse), and active-history attention (`AVA-VLA`).
  - **Dual-Track Horizon Audit, Rank Stability & Matched `RoBustVLA` Head-to-Head Slice**: Report Track 1 vs Track 2 Kendall's $\tau$ (`[TBD: l1_dualtrack_tau]`), 1,000-Dirichlet weight rank stability (`[TBD: l1_dirichlet_tau]`), and the matched-checkpoint `RoBustVLA` comparison proving what static leaderboards miss.
- **5.3 Cross-Environment Invariance: Single-Arm LIBERO ↔ Bimanual RoboTwin 2.0 (`Fig 3`, ~0.55p)**:
  - Present **Fig 3** (LIBERO Drop vs RoboTwin 2.0 Drop scatter with Class I / II / III quadrants + per-model `CETI`).
  - Highlight within-family invariance across BOTH environments (`pi0.5`/`pi0-fast`, `GR00T-N1.7`/`RoVLA`, `INTACT-zero`, `OpenVLA-OFT`) and report the headline **LIBERO Diagnostic False-Positive Rate** (`[TBD: l2_fp_rate]%` Class II artifacts filtered out before Layer 3) plus any **Class III** bimanual-amplified vulnerabilities.

---

### Section 6: Empirical Results II — Layer 3 Causal Intervention & White-Box Attribution (~2.15 pages — Pillar 2 Showcase)
- **6.1 Stage 3A: Isolating Zero-Training Engineering & Control-Schedule Bottlenecks (`Table 4` + `Fig 4` Inset, ~0.60p)**:
  - Present **Table 4**: representative original & perturbed language examples (`1GTp` Q3) alongside exact results of the **4-way `distractor_instruction` micro-control** (`.?` punctuation/template fix, length-matched neutral padding + 48-token truncation audit, prefix vs suffix ordering, neutral chatter vs conflicting in-scene goal).
  - Present `action_delay` `replan_horizon ∈ {1, 4, 8}` sweep (quantifying how much of the delay gap between `TBD-VLA`/`pi0.5` and `OpenVLA-OFT`/`UniVLA` is open-loop schedule vs learned dynamics) and `proprio_dropout` `hold` vs `zero` vs `small-noise` contrast (separating OOD zero shock from genuine proprio shortcut reliance).
  - Quantify the exact share of severe failures resolved with **zero retraining** (`[Type A]`, $R_{\text{eng}} \ge 0.70$).
- **6.2 Stages 3B & 3C: Data Coverage Gaps (`[Type B]`) vs. OOD Patch Memorization (`[Type C]`) (`Fig 4`, ~0.75p)**:
  - Present **Fig 4** (`R_ID` vs 3-axis `R_OOD` landscape across verified Class I failures, strictly normalized against Matched-Budget Clean-Only SFT Controls $\text{SR}_{\text{ctrl}}$, reporting complementary `SER` $= R_{\text{OOD,Axis1}}/R_{\text{ID}}$ and `CTR` $= R_{\text{OOD,Axis2}}/R_{\text{ID}}$ ratios, with halo markers showing clean retention $\Delta_{\text{clean}}$ and cross-domain side-effects $\Delta_{\text{cross}}$).
  - Dissect all **three held-out OOD axes** separately:
    1. **Severity Extrapolation (`SER`, `S1/S2 → S3`)**: Which models generalize smoothly to unseen extreme perturbation strength vs break down immediately past training severity.
    2. **Cross-Operator OOD Transfer (`CTR`, 4 Repurposed Visual Probes + Language/Proprio/Action Pairs)**: `motion_blur ↔ defocus_blur`, `occlusion → splash`, `camera_pose_shift → camera_shake_dynamic`, `gaussian_noise → compression`, `paraphrase → typo / distractor`, and `proprio_dropout_zero ↔ proprio_sensor_noise / hold` — exposing models that memorize single-operator surface patches (`R_ID >= 0.60`, `R_OOD < 0.35`, `[Type C]`) vs genuinely close a data prior gap (`[Type B]`).
    3. **Cross-Suite & Cross-Env Transfer (`3 LIBERO suites → held-out 4th suite`, plus RoboTwin 2.0 transfer where dual-env checkpoints exist)**: Tests task-invariant robustness vs task-memorized patching.
  - Include **`FT-Joint-LoRA` vs. Single-Factor Peaks & External Anchor `RoVLA`**: Quantify multi-modal capacity competition / negative interference ($\Delta_{\text{clean}}, \Delta_{\text{cross}}$) when repairing all modalities jointly vs. `RoVLA`'s multi-consistency regularization.
- **6.3 Stage 3D: White-Box Representation Drift, Linear Probing & Attention Dissection (`Fig 5`, ~0.80p Dedicated Deep Dive)**:
  - Present **Fig 5**:
    - **Panel A — Layer-Wise Information Survival & Closed-Loop Gauge Control**: Clean-vs-Perturbed SRS/CKA/$k$NN-15 drift AND `Clean→Pert` vs `Pert→Pert` Ridge linear-probe decodability ($R^2_{\text{obj}}$, 40-way Task-ID Ridge, visual-only 6-DoF EEF $R^2_{\text{eef|vis}}$, $t+\Delta$ future-state Ridge) across the 3 cutpoints (**Vision Encoder → VLM Cross-Modal Fusion → Action Head Input**), paired with closed-loop **Linear Gauge Control ($W_{\text{gauge}}$)** and modality **Shuffle Response ($\Delta_{\text{sep}}$: Agentview vs Wrist, True-Instr vs Distractor, Proprio vs Vision)**. Pinpoints *where* stubborn `[Type D]` / `[Type C]` failures originate—upstream perceptual erasure vs downstream readout/grounding collapse.
    - **Panel B — Cross-Modal Attention Hijacking, Gradient Conflict & Paired-Architecture Contrasts**: Quantifies distractor-token cross-attention hijacking, `Clean` vs `Perturbed` LoRA gradient cosine conflict (accuracy–robustness Pareto wall on `proprio_sensor_noise` / `action_delay`), and internal drift contrasts across paired architectures (`pi0.5` vs `pi0-fast`, `GR00T-N1.7` vs `RoVLA`, `INTACT-zero`).
  - Report the conditional **Stage 3B-Deep Escalation Ladder** (`LoRA Frozen ViT → Unfreeze-ViT + Action Head → Full-FT`) on flagship `[Type D]` candidates, confirming true representation/architectural ceilings rather than LoRA-rank limits; explicitly surface any `[Mixed / Partial]` cases.

---

### Section 7: Architecture-Specific Design Prescriptions, Limitations & Conclusion (~0.55 pages)
- **7.1 Actionable Design Playbook (Root Cause × Architecture)**: Crisp 4-tier synthesis translating `VLA-Diag` findings into concrete practitioner rules: when adapter/template/horizon engineering suffices (`[Type A]`), when lightweight targeted augmentation generalizes cleanly (`[Type B]`), when invariance/consistency objectives like `RoVLA` are required over naive augmentation (`[Type C]`), and when encoder frequency/viewpoint invariance, grounding, or world-model/action-head redesign is mandatory (`[Type D]`).
- **7.2 Limitations & Scope**: Dual-simulator contrast (MuJoCo + SAPIEN DR) vs physical hardware gap (real-robot verification of flagship Class I pairs as clear next step); single-factor vs compound perturbations; LoRA capacity check scope.
- **7.3 Conclusion & Open-Source Release**: Release of `VLA-Diag` simulator-agnostic middleware, Manifest v2, 12 adapters + I/O contracts, Layer 0 CI gate suite, Layer 3 intervention & white-box probing harness, and automated paper-artifact build pipeline.

---

## 2. Appendix Blueprint (A.1–A.10 — Non-Duplicate, Auto-Generated)

*(Cleans v1's duplicate `A.4`/`A.5` headings and `tablefig2s` typo; 100% CI-generated from frozen JSONL/JSON artifacts.)*

| Appendix | Title | Contents & Reviewer Traceability |
| :--- | :--- | :--- |
| **A.1** | Manifest v2 Specification & Provenance Audit | Exact SHA-256, 40 LIBERO + 6–8 RoboTwin 2.0 tasks, zero legacy rows (`1GTp` W1/Q1), suite-matched `TASK_MAX_STEPS`. |
| **A.2** | Complete Operator Contract (`18 Core + 4 Held-Out OOD Probes`) | Full S0–S3 numeric schedules for LIBERO & matched RoboTwin 2.0 scales; transparent disposition table of all 22 v1 operators. |
| **A.3** | Layer 0 Forensic Audit & Gate Verification (**Fig A.1**) | Full zero-strength equivalence tables (`s=0` vs Clean), **Fig A.1** before/after buried-box proof (`CogACT`/`UniVLA` negative controls & `distractor_object` `k=5→0`), Gate 0.2 VLM+human $\kappa$ matrix & dual-bucket scores. |
| **A.4** | 12-Model Checkpoints, Adapters & Full I/O Contract Matrix | Exact repo/SHA (`INTACT-zero` `junhanpro` @ `6bed47a`), RGB views/resolutions, consumed proprio keys, `NC` verification, native chunks, `tokenizer_max_length`. |
| **A.5** | Statistical Methodology & Rank-Stability Sensitivity Audit | Suite-stratified task-clustered paired bootstrap ($B=10{,}000$), Holm-Bonferroni pairwise matrix, Kendall's $\tau$ under 1,000 Dirichlet weights & S1–S2 / S2–S3 slices (`PGxg` W2/Q2). |
| **A.6** | Dual-Track Execution Audit (Native vs. Unified Horizon) | Full 7-operator Track 1 vs Track 2 deltas & Kendall's $\tau$ across chunk-capable models (`PGxg` W3, `1GTp` Q2). |
| **A.7** | Layer 2 RoboTwin 2.0 Detailed Transfer Tables | Per-task, per-operator $\bar{D}_e$, $\rho_{\text{transfer}}$, $r_{\text{curve}}$, `CETI`, and Class I/II/III audit table. |
| **A.8** | Layer 3 Protocols, Threshold Sensitivity & Full-FT Sanity Check | Exact LoRA hyperparameters, Clean-Only SFT control curves, 3-axis OOD breakdown tables, $\pm 0.10$ threshold sensitivity audit, and targeted full-finetune vs LoRA verification. |
| **A.9** | Complete Per-Model × Per-Operator × Severity Tables (With 95% CIs) | Full clean re-run replacement of v1 Tables 7–9 + non-monotonicity audit (auto-generated). |
| **A.10** | Qualitative Instruction Examples, Attention Maps & Rollout Filmstrips | Extended `paraphrase` / `ambiguous` (`|G|=1` vs `>1`) / `distractor` (4-way 3A controls) / `typo` tables (`1GTp` Q3), attention visualizations, and trajectory filmstrips. |

---

## 3. Claim-to-Evidence & Falsifiable Branch Matrix

| Claim ID | Core Scientific Claim / Hypothesis | Artifact Binding & Owner | Figure / Table | Empirical Branching Protocol (No Confirmation Bias) |
| :---: | :--- | :--- | :--- | :--- |
| **C1** | Without zero-strength & single-factor gates, closed-loop VLA benchmarks misattribute pipeline/wrapper bugs to policy failures. | `artifacts/layer0_gate_report.json`, `artifacts/gate02_identifiability.json` (`model-experiments`) | **Table 2**, **Fig A.1**, Sec 3 | **Already Verified**: `benchmark_distractor_pool=5` (~25–30 pp) + `CogACT`/`UniVLA` `NC` proof + `distractor_object` `k=5→0` rebound + language/proprio code bugs. Report exact post-fix delta cleanly. |
| **C2** | Equal-weight 5-domain `Macro-RR` + `Tail-10%` + paired CIs uncover statistically significant rank inversions masked by clean SR. | `artifacts/paired_bootstrap_ci.json`, `artifacts/rank_stability_audit.json` (`model-experiments`) | **Table 1**, **Fig 2**, Sec 5.1–5.2 | Report exact Holm-Bonferroni significant inversions and Dirichlet Kendall's $\tau$; if specific domains/slices shift orderings, report those exact sensitivity drivers. |
| **C3** | Within-family architectural & training pairs (`pi0.5` vs `pi0-fast`, `GR00T-N1.7` vs `RoVLA`, `MolmoAct2`, `SmolVLA`, `INTACT-zero`) produce distinct, mechanism-linked robustness fingerprints. | `artifacts/paired_bootstrap_ci.json`, `artifacts/model_io_contracts.json` (`model-experiments`) | **Table 1**, **Fig 2B**, Sec 5.2 | Report paired $\Delta\text{RR} \pm 95\%$ CI for each of the 5 pairs, isolating where each architectural mechanism helps vs fails (e.g., `RoVLA` consistency gains vs persistent blind spots; `INTACT-zero` JEPA vs VLM VLAs). |
| **C4** | Native vs unified replan horizon shifts timing-sensitive control operators (`action_delay`) cleanly separable from core architectural rankings. | `artifacts/paired_bootstrap_ci.json` (`dual_track_kendall_tau`, `model-experiments`) | **Fig 2**, App A.6 | **Branch A** ($\tau \ge 0.80$): confirms architectural ordering is schedule-invariant while quantifying chunk effects on delay. **Branch B** ($\tau < 0.80$ on Action): headline finding proving single-horizon eval confounds architecture with replan cadence. |
| **C5** | Under matched models/tasks/budgets vs `RoBustVLA` (ICLR'26), static scores cannot distinguish Layer 0 bugs, Layer 2 false positives, or Layer 3 root causes. | `artifacts/paired_bootstrap_ci.json` (`robustvla_matched_slice`) + `artifacts/layer3_attribution_report.json` | Sec 5.2, Matched Slice | Directly juxtapose matched-slice static RR rankings against Layer 2 Class I/II verdicts and Layer 3 A/B/C/D attribution tags on identical failing `(model, op)` pairs. |
| **C6** | Cross-environment transfer to RoboTwin 2.0 separates embodiment-invariant **Class I** pathologies from single-env **Class II** false positives (and **Class III** bimanual failures). | `artifacts/layer2_transfer_matrix.json` (`model-experiments`) | **Table 1**, **Fig 3**, Sec 5.3 | **Branch A** (`Class II` substantial, e.g. $\ge 20\%$): headline "LIBERO False-Positive Rate" critique. **Branch B** (`Class I` $\ge 85\%$): validates which Layer 1 operators predict bimanual SAPIEN failure + isolates Class III failures. |
| **C7** | Zero-training Stage 3A controls isolate `[Type A]` engineering/template/truncation/horizon defects before any fine-tuning. | `artifacts/layer3a_controls.json` (`aug-finetune-probe`) | **Table 4**, **Fig 4A**, Sec 6.1 | **Example (`OpenVLA-OFT`/`AVA-VLA` distractor collapse)**: **Branch A** (`.?` / template fix recovers $\ge 70\%$): `[Type A]` prompt-engineering revelation. **Branch B** (collapse persists): confirmed semantic/attention failure routed straight to 3B–3D. |
| **C8** | `R_ID` vs 3-axis held-out `R_OOD` (vs Clean-Only SFT controls) cleanly separates `[Type B]` Data Coverage Gaps from `[Type C]` OOD Patch Memorization. | `artifacts/layer3_attribution_report.json` (`aug-finetune-probe`) | **Table 1**, **Fig 4B**, Sec 6.2 | Always subtract matched-budget Clean-Only SFT control ($\text{SR}_{\text{ctrl}}$); contrast high-`R_ID`/high-`R_OOD` (`Type B`) against high-`R_ID`/collapsed-`R_OOD` (`Type C`, e.g., failing cross-operator `motion_blur→defocus_blur` or `occlusion→splash`) & log $\Delta_{\text{clean}}/\Delta_{\text{cross}}$. |
| **C9** | Stubborn `[Type D]` (and `[Type C]`) failures exhibit localized internal representation/attention breakdown across `Vision Encoder → VLM Fusion → Action Head`, corroborated by paired architectures & escalation ladder check. | `artifacts/layer3_attribution_report.json` (`stage3d_zero` & `stage3d_post`, `aug-finetune-probe`) | **Fig 5**, Sec 6.3, App A.8 | Plot exact 3-cutpoint SRS/CKA/$k$NN-15 & dual Ridge probe curves + Gauge Control $W_{\text{gauge}}$ + Shuffle Response $\Delta_{\text{sep}}$ + distractor attention hijacking + `GR00T`/`RoVLA` & `pi0.5`/`pi0-fast` internal drift contrast; explicitly flag `[Mixed / Partial]` cases without forcing binary labels. |

---

## 4. Figure & Visual Design Specification (5 Main-Body Figures + Fig A.1)

| Fig | Title & Layout | Exact Visual Encoding | Input Artifact |
| :---: | :--- | :--- | :--- |
| **Fig 1** | **The `VLA-Diag` 4-Layer Causal Diagnosis & Attribution Funnel** *(Page 1–2 Teaser, full width)* | Left-to-right 4-layer pipeline (`L0 Hygiene` → `L1 12-Model Pairs` → `L2 LIBERO↔RoboTwin 2.0` → `L3 3A–3D Attribution & White-Box`) with bottom callout routing 4 real failing `(model, op)` cases from similar `-35 to -60 pp` drops into distinct verdicts (`Type A`, `Type B`, `Type C`, `Type D`). | Synthesized from `layer0`–`layer3` canonical JSONs |
| **Fig 2** | **12-Model × 18-Operator Fingerprints & 5 Built-In Architectural Pair Contrasts** *(Sec 5.2, full width, 2-panel)* | **Panel A**: Colorblind-safe 12×18 `RR %` heatmap grouped by 5 domains, rows grouped by paradigm, hatched `NC` badges for Vision-Only negative controls, Dual-Track delta markers on the 7 audited ops. **Panel B**: Dedicated **5-Pair Mechanism Contrast Strip** (`pi0.5` vs `pi0-fast`, `GR00T-N1.7` vs `RoVLA`, `MolmoAct2`, `SmolVLA`, `INTACT-zero`) showing paired $\Delta\text{RR} \pm 95\%$ CI across key failure axes + compact `RoBustVLA` slice callout. | `artifacts/paired_bootstrap_ci.json`, `artifacts/model_io_contracts.json` |
| **Fig 3** | **Cross-Environment Invariance: Single-Arm LIBERO vs. Bimanual RoboTwin 2.0** *(Sec 5.3, 2-panel)* | **Panel A**: 2D scatter (`x` = $\bar{D}_{\text{LIBERO}}$, `y` = $\bar{D}_{\text{RoboTwin}}$) with 95% paired CI crosses, shaded **Class I (Intrinsic)** diagonal ($\rho \in [0.4, 2.5]$), **Class II (LIBERO False-Positive)** bottom-right zone, **Class III (Bimanual-Amplified)** top-left zone; shapes encode intersection models (including pairs `pi0.5`/`pi0-fast`, `GR00T`/`RoVLA`, `INTACT-zero`). **Panel B**: Per-model `CETI` & Class I/II/III stacked share. | `artifacts/layer2_transfer_matrix.json` |
| **Fig 4** | **Layer 3A–3C Causal Repairability & 3-Axis OOD Generalization Landscape** *(Sec 6.1–6.2, full width, 2-panel)* | **Panel A**: Stage 3A zero-training recovery bars ($R_{\text{eng}}$) for `distractor_instruction` 4-way controls, `action_delay` `replan_horizon ∈ {1,4,8}` sweep, and `proprio` `hold` vs `zero`. **Panel B**: Stage 3B/3C `R_ID` (x) vs 3-axis `R_OOD` (y, with per-axis mini-glyphs for Severity `SER` / Cross-Op `CTR` / Cross-Suite & `FT-Joint-LoRA` vs `RoVLA`) over shaded `[Type B]`, `[Type C]`, `[Type D]`, `[Mixed]` zones, halo encoding collateral $\Delta_{\text{clean}}/\Delta_{\text{cross}}$. | `artifacts/layer3a_controls.json`, `artifacts/layer3_attribution_report.json` |
| **Fig 5** | **Layer 3D White-Box Representation Drift, Linear Probing & Attention Dissection** *(Sec 6.3, full width, 2-panel)* | **Panel A**: Layer-wise Clean-vs-Perturbed SRS/CKA/$k$NN-15 drift & dual Ridge probe decodability curves across `Vision Encoder → VLM Cross-Modal Fusion → Action Head Input` + closed-loop Gauge Control $W_{\text{gauge}}$ & Shuffle Response $\Delta_{\text{sep}}$ across architectural pairs (`pi0.5`/`pi0-fast`, `GR00T`/`RoVLA`, `UniVLA`, `INTACT-zero`). **Panel B**: Cross-modal distractor attention-hijacking ratio bars + LoRA gradient cosine conflict & Stage 3B-Deep escalation inset. | `artifacts/layer3_attribution_report.json` |
| **Fig A.1** | **Layer 0 Forensic Audit Visual Proof** *(Appendix A.3)* | Before vs After Gate 0.1 bars for `CogACT`/`UniVLA` negative controls (`-27/-25 pp → 0.0 pp`), `distractor_object` `k=5→0` rebound before vs monotonic drop after fix, and `ambiguous_instruction` $|G_{\text{valid}}|=1$ curves. | `artifacts/layer0_gate_report.json`, `artifacts/gate02_identifiability.json` |

---

## 5. Anticipated NeurIPS 2027 D&B Reviewer Pre-Mortem

1. **"RoboTwin 2.0 is still simulation — how do you know Class I failures hold on real robots?"** → Pre-empted in Sec 4.2 & 7.2: frame Layer 2 rigorously as filtering **single-simulator & single-embodiment overfitting** across maximal simulator/morphology contrast (single-arm MuJoCo ↔ bimanual SAPIEN + strong DR) at 300k-rollout paired statistical power; note physical spot-verification as transparent future scope.
2. **"Could low LoRA `R_ID` be a LoRA-capacity limit rather than `[Type D]`?"** → Pre-empted in Sec 4.3, 6.3 & App A.8: dual-evidence requirement—conditional **Stage 3B-Deep Escalation Ladder** (`LoRA Frozen ViT → Unfreeze-ViT + Action Head → Full-FT`) on flagship Type D candidates + **Stage 3D white-box CKA/Ridge/Gauge Control** proof of upstream/structural collapse.
3. **"Are Layer 2 ($\rho \in [0.4, 2.5]$) and Layer 3 ($0.70 / 0.60 / 0.35$) thresholds arbitrary?"** → Pre-empted in Sec 4.2–4.3 & App A.8: continuous metrics always reported alongside discrete tags, explicit `[Mixed / Partial]` zone, and Appendix A.8 **$\pm 0.10$ Threshold Sensitivity Audit**.
4. **"Why compress 22 v1 operators to 18?"** → Pre-empted in Sec 4.1 & App A.2: complete 22-operator disposition ledger showing collinear/duplicate removal plus repurposing of all 4 pruned visual operators as the unbiased **Layer 3C cross-operator OOD transfer pool**.

---

## 6. Automated LaTeX Data-Binding Pipeline (`scripts/build_paper_artifacts.py`)

Bound verbatim to the **8 canonical JSON artifacts** emitted by `model-experiments` (Layer 0–2) and `aug-finetune-probe` (Layer 3):

```text
artifacts/layer0_gate_report.json      ──▶ generated/macros_protocol.tex (gate_0_4_provenance) + generated/table2_layer0_gates.tex + generated/fig_a1_layer0_audit.pdf
artifacts/gate02_identifiability.json  ──▶ generated/table2_layer0_gates.tex + generated/fig_a1b_identifiability.pdf
artifacts/model_io_contracts.json      ──▶ generated/table3_models_pairs.tex + generated/table_a4_adapters.tex
artifacts/paired_bootstrap_ci.json     ──▶ generated/table1_4d_card.tex (Cols 1–7) + generated/fig2_pairs_heatmap.pdf + generated/table_a6_dualtrack.tex + generated/table_robustvla_slice.tex
artifacts/rank_stability_audit.json    ──▶ generated/table_a5_stability.tex + generated/macros_stability.tex
artifacts/layer2_transfer_matrix.json  ──▶ generated/table1_4d_card.tex (Col 8) + generated/fig3_transfer.pdf
artifacts/layer3a_controls.json        ──▶ generated/table4_3a_controls.tex + generated/fig4a_3a_controls.pdf
artifacts/layer3_attribution_report.json ─▶ generated/table1_4d_card.tex (Cols 9–10) + generated/fig4b_repair_ood.pdf + generated/fig5_whitebox_drift.pdf + generated/table_a8_whitebox.tex
```

Every prose placeholder (`[TBD: ...]`) binds via LaTeX `\newcommand` from `generated/macros_*.tex`, and CI fails compilation if any artifact SHA mismatches `manifest_v2_sha256` or any Gate 0.1–0.4 status is not `PASS`.
