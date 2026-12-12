# VLA-Diag (v2.0) — Layer 3 Attribution & White-Box Probing Specification

> **Status**: **FROZEN (v2.0)** — Companion specification to `FRAMEWORK_V2_SPEC.md` (`VLA-Diag` v2.0) and `eval-audit-findings.md` (`Cqhddyb/LIBERO-MOR` commit `413a380d`).  
> **Owner Session**: `aug-finetune-probe` (Layer 3: Stages 3A–3D).  
> **Synced Siblings**: `bench-framework` (overall framework & `RoboTwin 2.0` Layer 2) · `model-experiments` (Layer 0/1/2 execution, protocol fixes & Manifest v2).  
> **Compute Target**: **`5090-12~15`** (4× NVIDIA RTX 5090, 32 GB VRAM/GPU; explicit VRAM guardrails and escalation triggers in Section 6).  
> **Execution Priority**: **P0 = Stage 3A (Zero-Training Controls) + Stage 3D-Zero (Frozen INTACT-Grade White-Box Probes)** → **P1 = Stage 3B/3C (Controlled LoRA + 3-Axis OOD)** → **P2 = Stage 3D-Post (Post-FT Delta & Gradient Conflict)**.

---

## 1. Mission & Scientific Positioning (Beyond `RoBustVLA` and `RoVLA`)

### 1.1 Core Scientific Thesis
`RoBustVLA` (Guo et al., ICLR 2026) and `RoVLA` (Luo et al., arXiv:2605.19678) adopt a **score-maximization paradigm**: propose a robustness-training objective and report higher average success rate. That paradigm leaves the central scientific question unanswered: **for any closed-loop VLA failure, what fraction is a zero-cost interface artifact, what fraction is a missing training-data support gap, what fraction is narrow surface-patch overfitting, and where do data augmentation and consistency training hit an architectural or control-loop ceiling?**

Layer 3 repurposes **zero-training controls, controlled augmentation fine-tuning, and INTACT-grade white-box representation diagnostics** into a **falsifiable causal attribution instrument** that maps every Layer-2-verified failure onto the **VLA Repairability Frontier**:

- **`[Type A]` Engineering / Interface / Control Schedule** (eliminable with zero weight updates in Stage 3A).
- **`[Type B]` Data Coverage Gap** (repaired cleanly in-distribution *and* across held-out OOD axes without Clean forgetting).
- **`[Type C]` OOD Generalization Bottleneck / Patch Memorization** (repaired in-distribution, but collapses under unseen severity, unseen paired operator, or unseen suite/environment — marking the exact regime where invariance/consistency regularization such as `RoVLA` adds value).
- **`[Type D]` Representation or Control-Loop Architectural Bottleneck** (stubborn ceiling or severe collateral collapse even under targeted augmentation / visual unfreezing, corroborated by white-box information loss, failed closed-loop linear Gauge Control, and paired model triangulation).
- **`[Mixed / Partial]`** (explicit borderline tag routed into Stage 3D white-box decomposition — never forced into an arbitrary binary call).

### 1.2 Scientific Role of `RoVLA` as External Anchor
Instead of treating `RoVLA` merely as another row on a leaderboard, Layer 3 evaluates `RoVLA` (without retraining) alongside standard models (`OpenVLA-OFT`, `pi0.5`, `GR00T-N1.7`, `INTACT-zero`) under identical `(R_eng, R_ID, R_OOD, Δ_clean, Stage 3D)` probes:
1. **Separating Coverage vs. Invariance**: Standard single-factor LoRA may match `RoVLA` on in-distribution $R_{\text{ID}}$ while trailing sharply on $R_{\text{OOD}}$ (cross-operator & cross-severity), isolating the true gain of multi-consistency regularization to the **Type B ↔ Type C** boundary.
2. **Establishing Shared Architectural Ceilings**: Failures where *both* targeted augmentation fine-tuning *and* consistency-trained `RoVLA` plateau (e.g., severe unknown `action_delay`, target-occluding `occlusion` S3, or biased `proprio_sensor_noise`) provide decisive evidence of **Type D** bottlenecks requiring architectural and control-loop redesign rather than additional augmentation.

---

## 2. Four-Type Falsifiable Hypothesis Matrix (5 Canonical Failure Families)

> Operator IDs strictly follow **Manifest v2** (`FRAMEWORK_V2_SPEC.md` Sec. 4.1). All Stage 3 experiments require **Gate 0.1 (`benchmark_distractor_pool=0`, `|SR(S0) - SR(Clean)| == 0.00 pp`)** to eliminate v1's verified ~25–30 pp MuJoCo buried-box physics artifact.

| Failure Family (Manifest v2 IDs) | v1 Empirical Signal (Post-Audit Context) | **Type A**: Zero-Training Artifact (`Stage 3A`) | **Type B**: Data Coverage Gap (`Stage 3B + 3C`) | **Type C**: OOD Generalization Bottleneck (`Stage 3C`) | **Type D**: Representation / Architecture Ceiling (`Stage 3B-Deep + 3D`) | Primary Stage 3D White-Box Probes |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Visual Blur**<br>`motion_blur` (Core)<br>`defocus_blur` (3C OOD) | `UniVLA` collapses at S1 (`k=5px`, 4.0% SR); `OpenVLA-OFT`/`pi0.5` collapse at S3 (`k=15px`, 0–2%); `TBD-VLA` stable (~65%). | Image resize/interpolation mismatch, color/norm misalignment, or Gate 0.1 pipeline drop. | Frozen-ViT LoRA w/ `motion_blur` (S1–S2) recovers ID and transfers cleanly across blur kernels/S3. | High $R_{\text{ID}}$ on `motion_blur` S1–S2, but collapses on `S3` (`SER`), `defocus_blur`, `gaussian_noise`, or held-out suite. | Frozen ViT hits hard S3 ceiling (high-freq bias / `UniVLA` latent-action visual tokenizer collapse); requires ViT unfreezing or temporal deblurring. | `C1–C3` SRS/CKA/$k$NN-15; `Clean→Pert` vs `Pert→Pert` Ridge $R^2_{\text{obj}}$; closed-loop **Gauge Control** $W_{\text{gauge}}$; low/high-pass spectral sensitivity. |
| **Partial Visibility**<br>`occlusion` (Core)<br>`splash` (3C OOD) | Strongest shared vulnerability (v1 mean RR 32.7%; monotonic S1→S3 10%→20%→40% polygon collapse across 7/7 models). | Single-view vs dual-view injection mismatch or wrist-camera unused in adapter contract. | LoRA w/ polygon cutout teaches model to ignore mask edges and route to wrist view + proprio ($R_{\text{ID}} \ge 0.60$, transfers to `splash` & S3). | Recovers on polygon S1–S2 only; fails on translucent `splash`, 40% S3 coverage, or 4th suite / `RoboTwin`. | **Markovian single-frame information ceiling**: when static 40% mask covers target center/contact, single-frame policies fail even after full-FT; temporal memory / JEPA world model (`INTACT-zero`) separates. | **Target-BBox-Hit stratified SR**; Agentview vs Wrist **Shuffle Response** $\Delta_{\text{sep}}$ & cross-view attention shift; mask-edge attention leakage; `Pert→Pert` $R^2_{\text{obj}}$. |
| **Instruction Distraction**<br>`distractor_instruction` (Core)<br>`paraphrase`, `typo` (3C pairs) | Extreme split: `OpenVLA-OFT` (0.4% RR) & `AVA-VLA` (1.4% RR) collapse at S1; other 5 models hold 60–73%. Code audit exposed `.?` bug & `SmolVLA` 48-token cap. | **Primary suspect**: `punct_only` (`.?`), `tokenizer_max_length=48` truncation, or prefix/suffix position sensitivity yields $R_{\text{eng}} \ge 0.70$. | Short language/cross-modal LoRA w/ normalized distractor clauses fixes LIBERO 40-sentence template overfitting cleanly. | Model learns positional shortcut (e.g., ignore suffix) and collapses when clause order flips or conflicting in-scene goals appear. | Post-SFT VLM language-grounding collapse or coarse global-pooled language conditioning fails to disentangle multi-clause semantics without VLM unfreezing/replay. | **40-way Task-ID Ridge Probe** (`Clean→Pert` vs `Pert→Pert`); **Distractor Cross-Attention Hijacking Ratio**; True-Instruction vs Distractor **Shuffle Response** $\Delta_{\text{sep}}$. |
| **Proprioception Failure**<br>`proprio_dropout_hold`, `proprio_dropout_zero`, `proprio_sensor_noise` (Core)<br>*(vs Env `initial_pose_shift`)* | v1 `missing_proprioception` S3 crushed `OpenVLA-OFT` (6.5%), `AVA-VLA` (5.0%), `TBD-VLA` (0.5%), while `pi0.5`/`GR00T`/`CogACT`/`UniVLA` held. Audit showed v1 `eef_pose_noise` was dead sensor code + reset `qpos` bug. | `zero` maps to extreme OOD z-score under `norm_stats` (fixed by `train_mean` or clean `hold`); Vision-Only models (`CogACT`, `UniVLA`) confirmed `NC` ($\Delta\text{SR} \equiv 0$). | Modality Dropout (`zero`/`hold`) + sensor noise LoRA eliminates shortcut dependence on exact proprio without hurting Clean. | Training on `zero` fails to generalize to continuous `proprio_sensor_noise` or frozen `hold` (cannot detect corrupted state). | **Accuracy–robustness Pareto wall** without cross-modal uncertainty gating (down-weighting proprio hurts Clean precision; trusting it crashes under S3 noise) OR weak visual 3D EEF observability. | **Visual-Only EEF 6-DoF Ridge Probe** $R^2_{\text{eef|vis}}$; Proprio vs Vision **Shuffle Response** $\Delta_{\text{sep}}$ & IG attribution ratio; `Clean` vs `Prop-Noise` LoRA gradient cosine. |
| **Control Latency**<br>`action_delay` (Core)<br>`action_dropout`, `action_execution_noise` (cross-op) | Most universal monotonic decay across all 7 models (S3 `d=5` drops to 15.7–44.5% RR); much harsher than `action_dropout` (70.2% RR). | Mismatched native chunk length (`8/10/16`) vs replan horizon or stale queue accumulation resolved by `replan_horizon ∈ {1,4}` + stale-head drop. | Delay-aware temporal offset LoRA $(o_{t-\Delta}, s_{t-\Delta}) \to a_{t:t+H}$ ($\Delta \in \{0,1,3\}$) learns lead compensation on fixed low lag. | Fixed-delay training fails to extrapolate to `d=5` (`SER`), fails jittered delay, or causes **Clean overshoot ($\Delta_{\text{clean}} < -3\text{ pp}$)**. | **Open-loop chunking & unobservability ceiling**: single-frame stateless chunk policies face phase-inversion oscillation at contact transitions under unknown `d=5`; contrasts with forward-dynamics / block-iterative designs (`INTACT-zero`, `TBD-VLA`). | Continuous **trajectory overshoot**, oscillation spectrum, chunk-boundary jump, `Approach/Grasp/Place` failure phase breakdown; **$t+\Delta$ future-state Ridge Probe**; `Clean` vs `Delay` gradient cosine. |

---

## 3. Stage 3A — Zero-Training Engineering, Format & Control-Schedule Controls (P0)

**No model weights are updated.** Every Stage 3A control uses Manifest v2 seeds, suite-matched episode caps `TASK_MAX_STEPS = {libero_spatial: 220, libero_object: 280, libero_goal: 300, libero_10: 520}`, locked LIBERO render resolution **`256×256`** (`motion_blur` scaled across environments via `odd(round(k_256 * min(H,W) / 256))`, `k_256 ∈ {5, 9, 15}`), `set_wait_phase(True/False)` around `num_steps_wait`, and emits `artifacts/layer3a_controls.json`. Every JSONL row also forwards standardized `last_diagnostics` telemetry (`tokenizer_max_length`, `prompt_token_len`, `tokenizer_truncated`, `replan_horizon`, `norm_stats_ref`).

### 3.1 Precondition — Gate 0.1 Parity Verification (Coordinated with `model-experiments`)
- Confirm `benchmark_distractor_pool=0` for all non-`distractor_object` episodes and `|SR(S0) - SR(Clean)| == 0.00 pp` on sentinel models (`OpenVLA-OFT`, `pi0.5`, `CogACT`, `UniVLA`).
- **Forensic Bridge**: For `3A-1` (`distractor_instruction` `.?` bug), optionally run one small `10-task × 5-seed` diagnostic slice reproducing the exact v1 `.?` string *on the Gate-0.1-fixed simulator* so the paper cleanly decomposes v1's 92% → 0.5% collapse into `(i) MuJoCo buried-box loss`, `(ii) .? punctuation shock`, and `(iii) genuine semantic distraction`.

### 3.2 Stage 3A Micro-Control Suite

| Control ID | Target Operator(s) | Exact Zero-Training Variants | Target Models (P0 Priority) | Rollout Budget (40 tasks × 5 seeds fast / 10 seeds final) |
| :--- | :--- | :--- | :--- | :--- |
| **3A-1** | `distractor_instruction` | 1. `punct_only`: Clean instruction + trailing `"."` (reproducing `.?` in prompt template, **zero distractor words**)<br>2. `distractor_normalized`: Clean separator + distractor clause, **no trailing `.?`**<br>3. `length_matched_filler`: Neutral padding matched to S1/S2/S3 token counts + **exact token-truncation audit log** (critical for `SmolVLA` `tokenizer_max_length=48` and `pi0-fast` `180`)<br>4. `clause_order`: Distractor **prefix** vs **suffix** (matched length & punctuation)<br>5. `semantic_contrast`: **Off-topic chatter** (*"The weather is mild today."*) vs **conflicting in-scene manipulation goal** (*"Put the mug on the stove."*) | `OpenVLA-OFT`, `AVA-VLA`, `SmolVLA`, `pi0.5`, `pi0-fast` *(+ `RoVLA` once ready)* | 5–6 variants × 200 (fast P0) → 400 (final 10-seed) eps/model |
| **3A-2** | `action_delay` (`d ∈ {1, 3, 5}`) | 1. **Replan-Horizon Sweep**: `replan_horizon ∈ {1, 4, 8, native}` under matched suite `TASK_MAX_STEPS`<br>2. **Queue-Alignment Control**: `naive_fifo` vs `drop_stale_head` (advance chunk index by `d` upon replan) vs `temporal_ensemble` ($\lambda = 0.01$)<br>3. Log physical latency equivalence and chunk-boundary jumps | `OpenVLA-OFT`, `pi0.5`, `TBD-VLA`, `INTACT-zero` (`junhanpro` @ `6bed47a`) | 3 delays × 4–5 schedule configs × 200 → 400 eps/model |
| **3A-3** | `proprio_dropout_*` & `proprio_sensor_noise` | 1. **Orthogonal Replacement Contrast** at $p \in \{0.20, 0.50, 1.00\}$ (atomic all-key drop, post-wait `on_wait_complete(settled_obs)` clean snapshot buffer): `clean_hold` vs `zero` vs `train_mean` vs `small_noise` ($\sigma=0.01$) vs locked **coherent 8-D `proprio_sensor_noise`** (`joint` $\sigma_q\in\{0.01,0.03,0.06\}$ rad, `eef_pos` $\sigma_p\in\{0.005,0.015,0.03\}$ m, right-multiplied unit-quaternion `eef_quat` $\sigma_\theta\in\{0.015,0.045,0.09\}$ rad, `gripper_qpos` $\sigma_g\in\{0.001,0.003,0.006\}$ m clipped `[0.0, 0.04]`)<br>2. **Norm-Stats Shock Audit**: compute exact normalized z-score $\|z_{\text{zero}} - \mu_{\text{train}}\| / \sigma_{\text{train}}$ per model<br>3. Verify Vision-Only `NC` (`CogACT-Libero`, `UniVLA`) yield exact $\Delta\text{SR} \equiv 0$ and skip | `OpenVLA-OFT`, `AVA-VLA`, `TBD-VLA`, `pi0.5`, `GR00T-N1.7` | 3 rates × 4–5 rules × 200 → 400 eps/model |
| **3A-4** | `occlusion` (`f ∈ {0.10, 0.20, 0.40}`) | **View-Isolation Behavioral Control**: `agentview_only` vs `wrist_only` vs `dual_view` (seeded identical polygon mask fraction) | `OpenVLA-OFT`, `pi0.5`, `INTACT-zero` | 3 view modes × 3 severities × 200 eps/model |

### 3.3 Stage 3A Quantitative Metric & Trigger
$$R_{\text{eng}}(m, p) = \frac{\text{SR}_{\text{3A,fixed}}(m, p) - \text{SR}_{\text{pert}}(m, p)}{\text{SR}_{\text{clean}}(m) - \text{SR}_{\text{pert}}(m, p)}$$
- Triggered only when original drop $\text{SR}_{\text{clean}} - \text{SR}_{\text{pert}} \ge 10\text{ pp}$ (avoiding small-denominator noise).
- **`R_eng >= 0.70`** (with task-clustered paired 95% CI confirming significance & Exact McNemar $p < 0.01$) ⇒ classify **`[Type A] Engineering / Interface / Control Schedule`** (no retraining required; retain fixed interface if probing residual drop).

---

## 4. Stage 3B & 3C — Controlled Intervention Fine-Tuning & 3-Axis Held-Out OOD Probes (P1)

Executed strictly on **Layer-2-verified Class I intrinsic failures** (or top Stage-3A-cleared failures where $R_{\text{eng}} < 0.70$).

### 4.1 Model Roster for Intervention & Triangulation

| Role | Model | Paradigm | Scientific Function in Layer 3 |
| :--- | :--- | :--- | :--- |
| **Primary FT Target A** | **`OpenVLA-OFT`** | Prismatic-7B + L1 parallel continuous chunk regression (`chunk=8`) | Exposes sharp vulnerabilities across all 4 input/control domains; mature LoRA ecosystem. |
| **Primary FT Target B** | **`pi0.5`** | PaliGemma-3B + Continuous Flow Matching expert | Clean flagship (97% v1); complementary fingerprint (robust to language/proprio-zero, fragile to blur/occlusion/delay); tests FM repair ceiling. |
| **World-Model / Cross-Env Anchor C** | **`INTACT-zero`** (`Roboparty/INTACT-zero`, `dual-arm`, `junhanpro/` @ SHA `6bed47a`, **NEVER `junhanplus`**) | Search-free JEPA intent-to-action world model (BF16 + `torch.compile` + CUDA Graph) | Native LIBERO + RoboTwin 2.0 support; tests whether latent dynamics/intent architecture shifts the Type D ceiling on `action_delay` & `occlusion`. |
| **Targeted Paradigm Control (Optional FT / Full 3D)** | **`UniVLA`** (blur S1 collapse) · **`pi0-fast`** (FM vs AR) · **`MolmoAct2-LIBERO`** (3D spatial reasoning) · **`SmolVLA`** (450M scale) | Heterogeneous controls | Used primarily in Stage 3A + Stage 3D-Zero white-box triangulation (zero or minimal selective FT). |
| **External Robust-Training Anchor (Eval-Only)** | **`RoVLA`** (`HCPLab-SYSU/RoVLA`, arXiv:2605.19678) | GR00T N1.6 / InternVL-3.5 + IC/EC/OC multi-consistency + PGD | Direct paired control vs `GR00T-N1.7` and vs our Stage 3B/3C augmented LoRA checkpoints; never retrained. |

### 4.2 Stage 3B — Standardized LoRA Protocol & Mandatory Clean-Only Control Arm
Every Stage 3B targeted augmentation run **MUST** be paired with an identical-budget **Clean-Only Continued-SFT Control** ($\text{SR}_{\text{ctrl}}$):
- **Matched Training Budget**: Identical LoRA rank ($r=16$ or $32$, $\alpha=2r$), identical target modules (`q/k/v/o/gate/up/down` + projector + action head; ViT frozen in 3B), identical optimizer (`AdamW` / `8-bit AdamW`), LR schedule, seed, and exact step budget $N_{\text{steps}}$ per model family.
- **Data Mixture**: Standard LIBERO demonstrations (40 tasks, or 30 tasks in Axis 3 cross-suite split) with **50% clean + 50% targeted-perturbation episodes**.
  - For combined 3B + 3C evaluation, train perturbations strictly on **`S1–S2`** (reserving `S3` unseen for Stage 3C Axis 1).
  - Run an additional **`S1–S3` ID-ceiling check** *only* on cases where `S1–S2` fails to reach $R_{\text{ID}} \ge 0.60$, separating missing-S3 coverage from true Type D ceilings.
- **Minimal Sufficient Fine-Tuning Matrix** (per primary target model, skipping already-immune operators such as `pi0.5` on `distractor_instruction` / `proprio_dropout_zero`):
  1. `FT-Clean-Ctrl` (**mandatory baseline**, 0% augmentation, identical $N_{\text{steps}}$)
  2. `FT-Blur` (`motion_blur` S1–S2)
  3. `FT-Occl` (`occlusion` S1–S2)
  4. `FT-Distr` (`distractor_instruction` S1–S2 — primary on `OpenVLA-OFT`)
  5. `FT-Prop-Zero` (`proprio_dropout_zero` S1–S2) & `FT-Prop-Noise` (`proprio_sensor_noise` S1–S2)
  6. `FT-Delay` (delay-aware temporal pairing $(o_{t-\Delta}, s_{t-\Delta}) \to a_{t:t+H}$, $\Delta \in \{0, 1, 3\}$)
  7. `FT-Joint-LoRA` (multi-modal mixture of all active factors above; run at $1\times N_{\text{steps}}$ and $2\times N_{\text{steps}}$ to quantify cross-modal negative interference / capacity competition vs single-factor peaks & `RoVLA`)
- **Conditional Stage 3B-Deep Escalation (Tier 4 / Type D Confirmation)**:
  - Triggered **strictly** on stubborn cases where Stage 3B LoRA yields $R_{\text{ID}} < 0.40$ or `[Mixed / Partial]` (expected candidates: `motion_blur` S3, `occlusion` S3, `proprio_sensor_noise` S3, `action_delay` S3).
  - Escalation ladder: **`LoRA (Frozen ViT)` → `Unfreeze-ViT + Action Head` (keeps 7B LLM frozen/LoRA — fits 5090 32 GB!) → `Full-FT`** (3B via 4×5090 ZeRO-3; 7B escalated to 80 GB node only if ViT-unfreeze remains inconclusive).

### 4.3 Stage 3C — 3-Axis Held-Out OOD Generalization Probe
Applied to every Stage 3B checkpoint achieving $R_{\text{ID}} \ge 0.60$ (and logged for `[Mixed]` cases):
1. **Axis 1 — Severity Extrapolation (`SER`, `S1/S2 → S3`)**: Train strictly on `S1–S2`; evaluate on unseen `S3`.
2. **Axis 2 — Cross-Operator OOD Transfer (`CTR`)**: Evaluate on unseen paired operators using the **4 held-out visual probes pruned from Layer 1 Core** plus language and proprio pairs:
   - `motion_blur` (train) ↔ `defocus_blur` (eval)
   - `occlusion` (train) → `splash` (eval)
   - `camera_pose_shift` (train) → `camera_shake_dynamic` (eval, fixed true per-frame jitter)
   - `gaussian_noise` (train) → `compression` (eval)
   - `paraphrase` (train) → `typo` & `distractor_instruction` (eval); `distractor_instruction` (train suffix) → reversed prefix & unseen conflicting-goal templates
   - `proprio_dropout_zero` (train) ↔ `proprio_sensor_noise` & `proprio_dropout_hold` (eval)
   - `action_delay` (train) → `action_dropout` & `action_execution_noise` (eval)
3. **Axis 3 — Cross-Suite & Cross-Environment Transfer (`R_suite` / `R_env`)**:
   - Train augmentation on **3 LIBERO suites (30 tasks)** → evaluate on **held-out 4th suite (10 tasks)** under the same perturbation (default fast split: train `{Object, Goal, Spatial}` → hold out `LIBERO-10`, plus reverse `{Object, Goal, LIBERO-10}` → hold out `Spatial`).
   - Where dual-environment checkpoints exist (`INTACT-zero`, `pi0.5`, `RoVLA`), evaluate cross-environment transfer to `RoboTwin 2.0` (coordinated with `bench-framework`).

### 4.4 Formal Metrics, Statistical Tests & Locked Attribution Thresholds
Let $\text{SR}_{\text{clean}}, \text{SR}_{\text{pert}}$ be base-model performance, $\text{SR}_{\text{ctrl}}$ be the matched-budget Clean-Only SFT control, and $\text{SR}_{\text{aug}}$ be the augmented fine-tuned model:
$$R_{\text{ID}} = \frac{\text{SR}^{\text{ID}}_{\text{aug}} - \text{SR}^{\text{ID}}_{\text{ctrl}}}{\text{SR}_{\text{clean}} - \text{SR}_{\text{pert}}}, \qquad R_{\text{OOD},k} = \frac{\text{SR}^{\text{OOD},k}_{\text{aug}} - \text{SR}^{\text{OOD},k}_{\text{ctrl}}}{\text{SR}_{\text{clean}} - \text{SR}^{\text{OOD},k}_{\text{pert}}}, \qquad R_{\text{OOD}} = \frac{1}{3}\sum_{k=1}^{3} R_{\text{OOD},k}$$
$$\Delta_{\text{clean}} = \text{SR}^{\text{clean}}_{\text{aug}} - \text{SR}^{\text{clean}}_{\text{ctrl}}\ \text{(pp)}, \qquad \Delta_{\text{cross}} = \text{Macro-RR}^{\text{other}}_{\text{aug}} - \text{Macro-RR}^{\text{other}}_{\text{ctrl}}\ \text{(pp)}$$
- Also report complementary normalized ratios $\text{SER} = R_{\text{OOD,Axis1}} / R_{\text{ID}}$ and $\text{CTR} = R_{\text{OOD,Axis2}} / R_{\text{ID}}$ to highlight narrow memorization gaps.
- **Locked Decision Rules** (exact match to `FRAMEWORK_V2_SPEC.md` Sec. 6.1):

| Attribution Tag | Quantitative Trigger | Routing & Interpretation |
| :--- | :--- | :--- |
| **`[Type A]` Engineering / Interface / Control** | $R_{\text{eng}} \ge 0.70$ in Stage 3A | Zero-training fix resolves defect. |
| **`[Type B]` Data Coverage Gap** | $R_{\text{eng}} < 0.70$, $R_{\text{ID}} \ge 0.60$, $R_{\text{OOD}} \ge 0.50$, $\Delta_{\text{clean}} \ge -3\text{ pp}$ | Architecture capable; missing training support only. |
| **`[Type C]` OOD Generalization Bottleneck** | $R_{\text{eng}} < 0.70$, $R_{\text{ID}} \ge 0.60$, AND ($R_{\text{OOD}} < 0.35$ OR $R_{\text{ID}} - R_{\text{OOD}} \ge 0.30$) | Augmentation memorizes patches; requires invariance/consistency training (`RoVLA` regime). Route to Stage 3D. |
| **`[Type D]` Representation / Architecture** | $R_{\text{eng}} < 0.70$ AND ($R_{\text{ID}} < 0.40$ OR $\Delta_{\text{clean}} < -10\text{ pp}$ OR $\Delta_{\text{cross}} < -10\text{ pp}$) | Structural bottleneck; confirm via Stage 3B-Deep & Stage 3D white-box probes. |
| **`[Mixed / Partial]`** | Borderline ($R_{\text{ID}} \in [0.40, 0.60)$ or $R_{\text{OOD}} \in [0.35, 0.50)$) | Reported explicitly as Mixed and decomposed in Stage 3D. |

- **Statistical Rigor**: Every comparison (`aug` vs `ctrl`, `3A_fixed` vs `pert`, paired architecture contrasts) reports **Suite-Stratified Task-Clustered Paired Bootstrap 95% CI ($B=10{,}000$)** + **Exact McNemar Test $p$-value** on matched `(task, seed)` outcome flips (`✔→✘` vs `✘→✔`), matching `FRAMEWORK_V2_SPEC.md` Sec. 4.3 & INTACT Table XVI.

---

## 5. Stage 3D — Full-Tier INTACT-Inspired White-Box Representation & Architecture Attribution

To maximize scientific insight while keeping `5090-12~15` busy immediately during Phase 1, Stage 3D runs in two phases:
- **Stage 3D-Zero (P0, Zero Training — runs alongside Stage 3A on frozen pretrained checkpoints)**: executes Pillars 1–5 + closed-loop trajectory probes on Clean vs Perturbed across target models and paired architectural controls. Immediately pinpoints internal bottlenecks and prioritizes Stage 3B/3C compute.
- **Stage 3D-Post (P2, Post Fine-Tuning — runs after Stage 3B/3C)**: re-runs Pillars 1–5 on fine-tuned checkpoints, computes INTACT-style **First-Difference predictive correlations ($r_\Delta$)** between representation changes and closed-loop SR changes, and computes Pillar 6 **LoRA gradient-conflict matrices**.

> **Methodological Lineage**: Adapted directly from RoboParty Lab's INTACT representation diagnostic methodology (`INTACT_updated_4090_with_appendix.pdf`, Sec. III-D, IV-D, Appendix G/H/I/K), where post-training diagnostics achieve $r = 0.947\text{–}0.989$ correlation with closed-loop control SR. *(Note: `Roboparty/INTACT-zero` is private without credentials on the local Windows workstation; once accessed on `5090-12~15`, exact diagnostic script hooks in `junhanpro/` @ `6bed47a` will be aligned directly.)*

### 5.1 Standardized Hook Cutpoints, 4-Tier Adapter Probe Interface & Episode-Disjoint Cache
Every hooked VLA exposes **3 mandatory internal cutpoints** (strictly matching `FRAMEWORK_V2_SPEC.md` Sec. 6 & 8.2; `INTACT-zero` maps its `encoder` / `predictor` / `intent_head_in` to `C1/C2/C3`):
- **`C1_vision_encoder`**: Visual encoder / projector output tokens $z_{\text{vis}}$ (mean-pooled + spatial token map retained for attention/BBox analysis).
- **`C2_vlm_fusion`**: Mid-layer & final-layer multimodal VLM fusion representation $z_{\text{vlm}}$ (split into visual token span, instruction token span, and state token span).
- **`C3_action_head_in`**: Conditioning representation entering the action regression / diffusion / flow-matching / AR head $z_{\text{cond}}$, plus output action chunk $\hat{a}_{t:t+H}$.

**Locked 4-Tier Adapter Probe Contract (`UnifiedProbeDriver`, aligned verbatim with `eval-v2-execution-plan.md` Sec. 7)**:
1. **In-Process PyTorch** (`OpenVLA-OFT`, `UniVLA`, `CogACT-Libero`, `MolmoAct2-LIBERO`, `SmolVLA`, PyTorch `pi0.5`): exposes `get_probe_modules() -> {"C1", "C2", "C3"}` directly; `CutpointHookManager` & `GaugeInjectionHook` attach in-process.
2. **Isolated Worker / RPC** (`AVA-VLA`, `TBD-VLA`, `GR00T-N1.7-LIBERO`, `RoVLA`): exposes worker-side `get_probe_modules()` + RPC `set_probe_config(cutpoints, gauge_spec)` using `serialize_gauge_spec(...)` so `predict()` populates pooled `C1/C2/C3` numpy arrays inside `last_diagnostics["probe_features"]` and injects $W_{\text{gauge}}$ inside the worker forward pass (zero per-step tensor streaming).
3. **Compiled / CUDA Graph** (`INTACT-zero` `junhanpro` @ `6bed47a`, **NEVER `junhanplus`**): supports `probe_mode=True` (eager mode disabling `torch.compile(fullgraph=True)` + CUDA Graph) returning `{"C1": encoder, "C2": predictor, "C3": intent_head_in}`, cleanly restored to `probe_mode=False` on exit.
4. **JAX / Flax Native** (`pi0-fast`, native JAX `pi0.5`): `get_probe_modules()` returns `None` (`supports_torch_hooks=False`); exposes functional `predict_with_probes(obs, lang, state, cutpoints=("C1","C2","C3"), gauge_fn=None) -> (action, probe_dict)`.

**Strict Episode-Disjoint Probe Cache** (prevents temporal autocorrelation leakage, cf. INTACT Fig. 4 & App. K):
- Collect paired `(clean, perturbed)` state-action-latent snapshots along deterministic expert/clean rollout trajectories across all 40 LIBERO tasks (e.g., 40 tasks × 5–10 episodes, split strictly **by episode 80/20** into `probe_train` and `probe_test` — zero frames from a test episode ever appear in probe training).
- Per timestep $t$, cache: `(z_C1, z_C2, z_C3, pred_action_chunk, expert_action_chunk, gt_target_obj_3d, gt_eef_6d, gt_delta_eef_next_k, task_id, distractor_token_mask, occlusion_hits_target_bbox_frac)`.

### 5.2 The 6 Full-Tier White-Box Diagnostic Pillars

#### Pillar 1 — Representation Geometric Health (`SRS`, `r_eff`, `Radial CV`, `Mean Pairwise Cosine`)
Directly implements INTACT Eq. (6) & Table XIV at `C1/C2/C3` for Clean vs Perturbed:
- Compute normalized eigenvalues $\tilde{\lambda}_i$ of centered representation covariance, radial coefficient of variation $\eta = \text{std}(\|z\|_2)/\text{mean}(\|z\|_2)$, and theoretical chi-distribution radial CV $\eta_\chi(r_{\text{eff}})$:
  $$r_{\text{eff}} = \exp\!\Big(-\sum_i \tilde{\lambda}_i \log \tilde{\lambda}_i\Big), \qquad \text{SRS} = 100 \cdot \frac{r_{\text{eff}}}{d} \exp\!\left(-\left|\log \frac{\eta}{\eta_\chi(r_{\text{eff}})}\right|\right)$$
- **Diagnostic Power**: Distinguishes **dimensional collapse** ($r_{\text{eff}}\!\downarrow, \overline{\cos}\!\uparrow$, e.g., severe blur/occlusion merging distinct object states), **radial OOD shock** ($\eta$ deviating sharply from $\eta_\chi$, e.g., unnormalized zero-proprio or `.?` prompt shock), and **geometry-preserving coordinate rotation** (stable SRS despite action drop).

#### Pillar 2 — Episode-Disjoint Dual Frozen Ridge Probes (`Clean→Pert` vs `Pert→Pert`)
Closed-form L2-regularized Ridge regression (sweep $\lambda \in \{10^{-3}, \dots, 10^3\}$ via inner episode-disjoint CV; millisecond deterministic solve) over both single-step $z_t$ and INTACT transition features $[z_t; z_{t+1}; z_{t+1}-z_t; z_t \odot z_{t+1}]$ predicting 4 targets:
1. **Expert Action Chunk ($R^2_{\text{act}}$)** (native action coordinates);
2. **Target Object 3D Position & Relative EEF Offset ($R^2_{\text{obj}}$)**;
3. **Visual-Only EEF 6-DoF Pose ($R^2_{\text{eef|vis}}$)** (from `C1` RGB tokens alone — tests whether vision can replace missing/noisy proprioception);
4. **40-Way Task ID Linear Classification ($\text{Acc}_{\text{task}}$)** (from `C2` under `distractor_instruction`).

- **Dual-Probe Decisive Rule**:
  - `Clean→Pert` (fit Ridge on Clean, test on Perturbed): measures **feature shift**.
  - `Pert→Pert` (fit & test Ridge directly on Perturbed, episode-disjoint): measures **surviving decodable information**.
  - `Clean→Pert` collapses **AND** `Pert→Pert` stays high ⇒ **linearly recoverable shift (Type B/C)**; **both** collapse ⇒ **irreversible information loss (Type D)**.

#### Pillar 3 — Layer-Wise Global & Local Structure Alignment (`Centered Linear CKA`, `$k$NN-15 Overlap`, `Action R²`) + Predictive Validity
Directly implements INTACT Sec. III-D, Fig. 5 & Table XVIII/XIX:
- **Layer-Wise Collapse Profile (`C1 → C2_mid → C2_last → C3`)**: Centered Linear CKA, cosine drift $1 - \cos(z_{\text{clean}}, z_{\text{pert}})$, and standardized 15-nearest-neighbor overlap $\mathcal{O}_{15} = \text{mean}_i |\mathcal{N}_{15}(z^{\text{pert}}_i) \cap \mathcal{N}_{15}(z^{\text{clean}}_i)| / 15$ (excluding self; captures high-regime local neighborhood degradation even after CKA/$R^2$ saturate).
- **Action-Space Alignment**: $(R^2_{\text{act}}, \text{CKA}_{\text{act}}, \mathcal{O}_{15,\text{act}})$ between predicted action chunks and expert chunks.
- **Predictive Validity Audit**: Across `(model × perturbation × checkpoint)` units, report Pearson $r$, Spearman $\rho$, **First-Difference correlation $r_\Delta$** ($\Delta\text{metric}$ vs $\Delta\text{SR}$ before/after Stage 3B), and task-centered partial correlation — proving our probes track causal control performance rather than post-hoc anecdotes.

#### Pillar 4 — Live Closed-Loop Clean↔Perturbed Linear Gauge Control (INTACT Appendix G)
The strongest causal test separating coordinate shift from architectural ceilings:
- On `N_cal ∈ {16, 64}` paired Clean–Perturbed calibration episodes (episode-disjoint from eval), fit a **single linear map** $W_{\text{gauge}}: z^{\text{pert}}_{C_k} \mapsto \hat{z}^{\text{clean}}_{C_k}$ (Ridge with small $\lambda$) at cutpoint `C1` or `C2`/`C3`.
- Pair with a mandatory **Shuffled-Pair Null Control** ($W_{\text{shuf}}$, fitted on randomly permuted pairs to rule out trivial bias/memorization).
- Inject $W_{\text{gauge}}$ into the frozen policy **during live closed-loop LIBERO rollout** and measure recovery $R_{\text{gauge}}$:
  - High $R_{\text{gauge}}$ ($\gg R_{\text{shuf}} \approx 0$) ⇒ failure is causally a **linear gauge shift** inside an intact representation (fixable without architectural change).
  - Low $R_{\text{gauge}}$ despite optimal linear alignment ⇒ **causal proof of non-affine representation collapse or closed-loop dynamics bottleneck (`Type D`)**.

#### Pillar 5 — 4-Channel Forward Condition Shuffle Response ($\Delta_{\text{sep}}$) + Attention Hijacking + Gradient Attribution
1. **Zero-Backprop Condition Shuffle Response** (INTACT Eq. 14 & Table XVII, works identically across L1 regression, Diffusion, Flow Matching, AR, and JEPA):
   Holding all other inputs fixed, permute channel $c \in \{\text{true\_instr}, \text{distractor\_clause}, \text{proprio}, \text{agentview}, \text{wrist}\}$ across batch samples and compute RMS standardized action shift:
   $$\Delta_{\text{sep}}^{(c)} = \mathbb{E}\!\left[\sqrt{\frac{1}{D_a}\sum_{j=1}^{D_a}\frac{\big(\mu_j(x) - \mu_j(x^{\text{shuf}_c})\big)^2}{\sigma_{j,\text{ref}}^2 + \epsilon}}\right]$$
   - Under `distractor_instruction`: separates **instruction blindness** ($\Delta_{\text{true}} \to 0$) from **distractor hijacking** ($\Delta_{\text{distr}} \gg \Delta_{\text{true}}$).
   - Under `occlusion`: directly measures whether policy shifts causal reliance from $\Delta_{\text{agentview}}$ to $\Delta_{\text{wrist}}$ and $\Delta_{\text{proprio}}$.
2. **Cross-Modal Attention Hijacking Ratio & Spatial Leakage** (forward hooks on `OpenVLA-OFT`, `pi0.5`, `AVA-VLA`, `SmolVLA`):
   - `distractor_attn_hijack_ratio` = attention mass on distractor tokens / total language attention mass.
   - `occlusion_mask_attn_leakage` = attention mass on masked polygon patches / total visual attention mass; `wrist_to_agentview_attn_ratio`.
3. **Visual vs Proprioceptive Input-Gradient Attribution Ratio** (Integrated Gradients / $\text{Input} \times \text{Grad}$ on core models, cross-validated against $\Delta_{\text{sep}}$).

#### Pillar 6 — Optimization Gradient Conflict & Closed-Loop Control-Dynamics Probes
1. **Stage 3B/Joint LoRA Gradient Cosine Matrix** (Stage 3D-Post, INTACT Table XVII style): Compute pairwise cosine similarity $\cos(g_{p_i}, g_{p_j})$ between LoRA parameter gradients on Clean and each perturbation batch — mechanistically explains negative transfer ($\Delta_{\text{clean}} < 0$ on `FT-Delay` / `FT-Prop-Noise` and `FT-Joint-LoRA` capacity conflicts).
2. **Occlusion Target-Hit Stratification**: For every `occlusion` episode, compute `target_bbox_occluded_frac` (fraction of target object's projected 2D BBox covered by the polygon mask) and report stratified SR & $R^2_{\text{obj}}$ for `unoccluded_target (<10%)` vs `partially_occluded (10–60%)` vs `heavily_occluded (>60%)`.
3. **Action-Delay Closed-Loop Control Diagnostics**: Beyond binary SR, log (i) **EEF Overshoot Distance** (peak displacement past target grasp pose), (ii) **Oscillation Spectral Energy**, (iii) **Action Chunk-Boundary Discontinuity** $\|\Delta a_{\text{boundary}}\|_2 / \|\Delta a_{\text{intra}}\|_2$, (iv) **Failure Phase Breakdown** (`Approach / Grasp / Transport / Place`), and (v) **$t+\Delta$ Future-State Linear Probe** ($R^2_{\text{fwd},\Delta}$) measuring implicit forward dynamics in `C2/C3`.

### 5.3 Built-In Architectural Triangulation Pairs
Stage 3D anchors every `Type D` finding onto explicit controlled model pairs from the 12-model matrix (`FRAMEWORK_V2_SPEC.md` Sec. 4.2):
1. **`pi0.5` vs `pi0-fast`**: Isolates Continuous Flow Matching vs Discrete FAST AR tokenization on the same VLM family (critical for `action_delay`, `action_execution_noise`, `motion_blur`).
2. **`GR00T-N1.7-LIBERO` vs `RoVLA`**: Isolates standard generalist training vs IC/EC/OC multi-consistency + PGD adversarial training.
3. **`OpenVLA-OFT` / `pi0.5` vs `INTACT-zero` (`junhanpro` @ `6bed47a`) & `TBD-VLA`**: Isolates reactive single-frame chunk policies vs latent world-model / temporal block-diffusion policies on `action_delay` and `occlusion`.
4. **`MolmoAct2-LIBERO` vs `SmolVLA` vs `UniVLA`**: Isolates embodied 3D reasoning (`MolmoAct2`, 2×378px) vs compact 450M scale + 48-token cap (`SmolVLA`) vs discrete latent-action visual tokenization (`UniVLA`).

---

## 6. Verified Cluster Compute Allocation (`5090-12~15` & `H20-2~3`), VRAM Guardrails & Caveats

Verified hardware topology (from `model-experiments` inventory):
- **Primary Pool (`5090-12`, `5090-13`, `5090-14`, `5090-15`)**: **Four 8× NVIDIA RTX 5090 (32 GB VRAM/GPU) nodes = 32 GPUs total** (256 GB aggregate/node, 3.8–5.7 TB free on `/data` each; PyTorch `2.11+cu130`, `hf-mirror.com` & `storage.googleapis.com` HTTP 200; 22/32 GPUs idle at audit: `5090-13` 8/8, `5090-14` 8/8, `5090-12` 6/8).
- **High-VRAM Escalation Pool (`H20-2`, `H20-3`)**: **Two 8× NVIDIA H20-3e (141 GB HBM3/GPU) nodes = 16 GPUs total** (3.6–3.7 TB free on `/data2` each). **CRITICAL SAFETY RULE**: `H20-3` root filesystem `/` is 97% full — **NEVER write checkpoints, caches, or logs to `~` (`$HOME`) on `H20-3`; always write strictly under `/data2`** (enforced inside `launch_5090_stage3a_3d.sh`).

| Workload | Precision & Memory Strategy | Estimated Peak VRAM / GPU | Verified Cluster Dispatch Plan | Status & Escalation Rule |
| :--- | :--- | :--- | :--- | :--- |
| **Stage 3A (Zero-Training Controls)** | BF16 inference, `torch.no_grad()` | **1.5–17 GB** across all 12 models | **8-GPU/node** (or 24–32 GPU multi-node) shard across `5090-12~15` (`/data`). | **GREEN** — fits comfortably on single 5090. |
| **Stage 3D-Zero (Pillars 1–5 Forward + Live Gauge Control)** | BF16 4-tier `UnifiedProbeDriver` + immediate CPU `.float16` offload; Ridge/CKA/SRS/$k$NN on CPU/GPU | **8–19 GB** | Parallel across `5090-13` / `5090-14` (`/data`). | **GREEN** — fits comfortably on single 5090. |
| **Stage 3D-Zero/Post (Input-Grad IG & LoRA Grad Cosine)** | BF16 + `gradient_checkpointing` + `micro_bs=1` gradient accumulation | `pi0.5`: **16–20 GB**<br>`OpenVLA-OFT` (7B): **22–28 GB** | Prefer forward **$\Delta_{\text{sep}}$** across all 12 models; run 7B IG/Grad-Cosine on `5090-13` (tight) or route cleanly to `H20-2/3` (`/data2`). | **GREEN (via H20 fallback)** — zero OOM risk. |
| **Stage 3B & 3C (Single-Factor & Joint LoRA)** | BF16 LoRA (`r=16/32`) + `grad_ckpt` + `adamw_8bit` + `micro_bs=1–2` + grad accum | `INTACT-zero`: **10–16 GB**<br>`pi0.5` (3B): **18–24 GB**<br>`OpenVLA-OFT` (7B): **25–30 GB** | `INTACT-zero` & `pi0.5`: 8× parallel LoRA branches on single `5090-13/14` node.<br>`OpenVLA-OFT` (7B non-quantized BF16 LoRA): test on `5090-13` or dispatch directly to `H20-2/3` (`141 GB/GPU`, `/data2`). | **GREEN** — `H20-2/3` cleanly solves 7B BF16 LoRA headroom without 4-bit QLoRA compromise. |
| **Stage 3B-Deep (Targeted Tier 4 Unfreeze / Full-FT)** | Conditional only on stubborn cases ($R_{\text{ID}} < 0.40$ or `[Mixed]`) | • `OpenVLA-OFT` Unfreeze ViT + Action Head: **~26–30 GB**<br>• `pi0.5` Full-FT (3B): **~45–55 GB**<br>• `OpenVLA-OFT` 7B Full-FT: **~110–130 GB** | Run `pi0.5` 3B Full-FT & `OpenVLA-OFT` 7B Full-FT directly on `H20-2/3` (`8×141 GB`, `/data2`, never `~`) upon user approval. | **RESOLVED (H20-2/3 ready)** — still notify user before launching Full-FT jobs. |

> **Verified Wave 1 Checkpoint Caveats (Awaiting User Handoff)**:
> 1. **`INTACT-zero`**: `/data/chenqihang/intact-zero-arch-exp` on `5090-13` is **`junhanplus` (from `ef782d1` — STRICTLY DO NOT USE)**, and `/data/INTACT-zero/dual-arm` on `5090-15` only contains `hanbing/`. Private `Roboparty/INTACT-zero` SSH failed on cluster; awaiting user handoff of **`junhanpro/` @ SHA `6bed47a`** + LIBERO/RoboTwin checkpoints.
> 2. **`RoVLA` (`HCPLab-SYSU/RoVLA`)**: No pretrained checkpoint is publicly released on HuggingFace yet (Issue #1 open; `shuaiyangX/RoVLA` is an unrelated ViPRA `.msgpack` repo). Awaiting user decision on private checkpoint vs `8×5090` fine-tuning.
> 3. **All other 10 models** (`pi0-fast`, `pi0.5`, `MolmoAct2-LIBERO`, `SmolVLA`, + original 7 LIBERO models) are verified directly downloadable on `5090-13`.

---

## 7. Frozen Artifact JSON Schemas (4D Diagnostic Card Compatible)

All Layer 3 outputs reference `manifest_v2_sha256` and `model_io_contracts.json` for single-source-of-truth CI table/figure generation (`FRAMEWORK_V2_SPEC.md` Sec. 7.1 & 8.2).

### 7.1 `artifacts/layer3a_controls.json` (Stage 3A Output)
```json
{
  "schema_version": "vla-diag-layer3a-v2.0",
  "manifest_v2_sha256": "<sha256>",
  "gate01_verified": true,
  "records": [
    {
      "model": "OpenVLA-OFT",
      "operator": "distractor_instruction",
      "severity": "S1",
      "control_id": "3A-1",
      "variant": "punct_only",
      "n_tasks": 40,
      "n_seeds": 10,
      "sr_clean": 0.925,
      "sr_pert_base": 0.005,
      "sr_3a_fixed": 0.780,
      "r_eng": 0.842,
      "r_eng_ci95": [0.771, 0.903],
      "mcnemar_p": 1.2e-45,
      "auxiliary_audit": {
        "tokenizer_max_length": 256,
        "truncated_episode_frac": 0.0,
        "norm_stats_zscore_shock": null
      },
      "verdict_3a": "Type A",
      "pass_to_3b": false
    }
  ]
}
```

### 7.2 `artifacts/layer3_attribution_report.json` (Full Layer 3 Output Feeding Main Table 1 & Fig. 5)
```json
{
  "schema_version": "vla-diag-layer3-v2.0",
  "manifest_v2_sha256": "<sha256>",
  "model_io_contracts_ref": "artifacts/model_io_contracts.json",
  "attributions": [
    {
      "model": "pi0.5",
      "paradigm": "flow_matching",
      "operator": "motion_blur",
      "layer2_class": "Class I",
      "stage3a": {
        "r_eng": 0.04,
        "r_eng_ci95": [-0.03, 0.11],
        "cleared_type_a": false
      },
      "stage3b": {
        "ft_regime": "lora_frozen_vit",
        "train_severities": ["S1", "S2"],
        "n_steps": 5000,
        "sr_clean_base": 0.970,
        "sr_pert_base": 0.498,
        "sr_ctrl_clean": 0.968,
        "sr_ctrl_pert": 0.505,
        "sr_aug_clean": 0.955,
        "sr_aug_pert": 0.860,
        "r_id": 0.752,
        "r_id_ci95": [0.680, 0.818],
        "delta_clean_pp": -1.3,
        "delta_cross_pp": -0.8,
        "mcnemar_p_vs_ctrl": 3.4e-18,
        "deep_escalation": null
      },
      "stage3c": {
        "axis1_severity_s3_r": 0.21,
        "axis2_cross_op_pairs": {
          "defocus_blur": 0.34,
          "gaussian_noise": 0.08
        },
        "axis3_cross_suite_r": 0.42,
        "axis3_robotwin_r": null,
        "r_ood_macro": 0.28,
        "r_ood_ci95": [0.20, 0.36],
        "ser": 0.279,
        "ctr_primary": 0.452
      },
      "stage3d_whitebox": {
        "phase": "3D-Zero+3D-Post",
        "cutpoints": {
          "C1_vision_encoder": {
            "srs_clean": 58.2,
            "srs_pert": 31.4,
            "r_eff_clean": 92.1,
            "r_eff_pert": 47.8,
            "radial_cv_pert": 0.29,
            "cka_clean_pert": 0.41,
            "knn15_overlap": 0.19,
            "cosine_drift": 0.44,
            "ridge_clean_to_pert_r2": {"action": 0.22, "obj_3d": 0.31, "eef_vis": 0.48, "task_id_acc": null},
            "ridge_pert_to_pert_r2": {"action": 0.54, "obj_3d": 0.63, "eef_vis": 0.70, "task_id_acc": null}
          },
          "C2_vlm_fusion": {},
          "C3_action_head_in": {}
        },
        "gauge_control_closed_loop": {
          "cutpoint": "C1_vision_encoder",
          "n_cal_episodes": 64,
          "r_gauge": 0.38,
          "r_shuffled_null": 0.02
        },
        "condition_shuffle_delta_sep": {
          "true_instr": 1.18,
          "distractor_clause": 0.09,
          "proprio": 0.42,
          "agentview": 1.35,
          "wrist": 0.61
        },
        "attention_and_attribution": {
          "distractor_attn_hijack_ratio": null,
          "occlusion_mask_attn_leakage": null,
          "wrist_to_agentview_attn_ratio": 0.45,
          "vision_to_proprio_ig_ratio": 2.9
        },
        "control_and_opt_dynamics": {
          "grad_cosine_with_clean": 0.31,
          "target_bbox_hit_stratified_sr": null,
          "delay_overshoot_m": null,
          "chunk_boundary_jump_ratio": null,
          "fwd_dynamics_probe_r2": null
        },
        "paired_architecture_contrast": {
          "reference_model": "RoVLA",
          "delta_cka_c1": -0.22,
          "delta_r_ood": -0.31
        }
      },
      "final_attribution_tag": "Type C",
      "card_summary_fields": {
        "l3_repair_str": "0.75 -> 0.28",
        "dominant_root_cause": "Type C (OOD Generalization)"
      }
    }
  ]
}
```

---

## 8. Cross-Session Contracts & Execution Readiness

### 8.1 Interface to `model-experiments` (Aligned via `eval-v2-execution-plan.md` Sec. 7)
- **Hard Dependency**: Stage 3A clean final numbers & Stage 3D-Zero caches consume `model-experiments`' Gate 0.1 fix (`benchmark_distractor_pool=0`, `env_wrapper.py` exact match, `set_wait_phase`, `on_wait_complete`, `256×256` render lock, 8-D `proprio_sensor_noise`, Manifest v2 SHA) and `artifacts/model_io_contracts.json`.
- **Locked 4-Tier Adapter Probe Interface**: `vla_diag_layer3.hooks_torch.UnifiedProbeDriver` supports all 4 locked adapter classes seamlessly: (1) In-Process PyTorch `get_probe_modules()`, (2) Isolated RPC `set_probe_config(cutpoints, gauge_spec)` + `last_diagnostics["probe_features"]` + `serialize_gauge_spec()`, (3) `INTACT-zero` `probe_mode=True` eager toggle (`{"C1": encoder, "C2": predictor, "C3": intent_head_in}`), and (4) JAX/Flax `predict_with_probes(obs, lang, state, cutpoints, gauge_fn=None)`.

### 8.2 Interface to `bench-framework` (Aligned via `PAPER_OUTLINE_V2.md`, NeurIPS 2027 D&B)
- `artifacts/layer3a_controls.json` and `artifacts/layer3_attribution_report.json` adhere strictly to `FRAMEWORK_V2_SPEC.md` Sec. 6.1 thresholds and Sec. 7.1 4D Diagnostic Card columns, binding directly to **Table 4** (Stage 3A/3B/3C Attribution), **Figure 4** (Stage 3A & 3B/3C funnel), and **Figure 5** (Stage 3D-Zero INTACT white-box representation diagnostics).
- Stage 3D-Zero probe code is simulator-agnostic (reads standardized `(obs, latent, action, gt_state)` dicts), ready to plug straight into `RoboTwin 2.0` Layer 2 rollouts.

### 8.3 P0 Implementation Status & Deployment Checklist
1. **[DONE]** Verified cluster topology (`4× 8-GPU RTX 5090` `/data` + `2× 8-GPU H20-3e` `/data2`) and Wave 1 checkpoint caveats.
2. **[DONE]** Implemented standalone `vla_diag_layer3` package (`stage3a_controls.py`, `run_stage3a.py`, `probes_geometry.py`, `probes_ridge_gauge.py`, `probes_causal_dynamics.py`, 4-tier `UnifiedProbeDriver` in `hooks_torch.py`, `run_stage3d_zero.py`, `report_builder.py`, `scripts/launch_5090_stage3a_3d.sh`, and unit test suite).
3. **[PENDING USER GO-AHEAD]** Sync `vla_diag_layer3` onto `5090-13` (`/data/chenqihang/vla-diag`) once Gate 0.1 lands, and resolve Wave 1 checkpoints (`INTACT-zero junhanpro @ 6bed47a` & `RoVLA`) before launching **Stage 3A + Stage 3D-Zero** in parallel.
