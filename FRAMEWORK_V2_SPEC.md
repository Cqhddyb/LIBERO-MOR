# VLA-Diag (v2.0 Frozen Framework Specification)

> **Status**: **FROZEN (v2.0 — Naming, Venue & Narrative Locked)** — All 4 top-level architectural decisions plus official benchmark identity, target venue, and narrative priorities locked, incorporating verified codebase forensic findings from `Cqhddyb/LIBERO-MOR` (`commit 413a380d`, `eval-audit-findings.md`).  
> **Official Benchmark Name & Working Title**: **`VLA-Diag`** — *VLA-Diag: Cross-Environment Causal Diagnosis and Root-Cause Attribution for Vision-Language-Action Models*.  
> **Official Target Venue**: **NeurIPS 2027 Datasets & Benchmarks** (~May 2027 submission; 9-page main body + unlimited appendix).  
> **Primary Narrative Pillars**: (1) **Layer 3 Causal Intervention & White-Box Attribution** (3A–3D funnel, Clean-Only controls, 3-axis OOD extrapolation, CKA/linear-probe/attention dissection) and (2) **12-Model Architectural Pair Insights** (5 built-in mechanism contrasts across Flow Matching, FAST AR, Diffusion, Latent Action, Embodied Reasoning, Robust Consistency Training, Compact Scale, and JEPA World Models), backed by Layer 0 Hygiene Gates and Layer 2 RoboTwin 2.0 Verification.  
> **Parallel Session Owners**: Framework & Methodology (this spec) · `model-experiments` (Layer 0/1/2 execution & audit) · `aug-finetune-probe` (Layer 3 attribution & fine-tuning intervention).

---

## 1. Locked Top-Level Decisions (Option A Across All 4 Axes)

| # | Decision Axis | Locked Choice (Frozen) | Core Scientific Rationale |
| :--- | :--- | :--- | :--- |
| **D1** | **Positioning, Naming & Venue** | **Official name `VLA-Diag`**, targeting **NeurIPS 2027 Datasets & Benchmarks** (9-page main text, ~May 2027), positioned as a cross-environment causal diagnosis & root-cause attribution benchmark centering on **Layer 3 attribution/white-box analysis** and **12-model architectural pair insights**. | Breaks out of the ICLR 2027 `Informativeness = 1/1/2` trap (`PGxg`, `yuPs`, `1GTp`) where v1 was perceived as an incremental LIBERO perturbation expansion over `RoBustVLA` (ICLR 2026). LIBERO is strictly **Layer 1 Screening**; RoboTwin 2.0 is **Layer 2 Invariance Verification**; Layer 3 delivers **Causal & White-Box Root-Cause Attribution**. |
| **D2** | **Layer 2 Second Environment** | **`RoboTwin 2.0`** via a **Targeted Failure Transfer Matrix** (`6–8` diverse bimanual tasks × `10` seeds × `6–8` high-impact Layer 1 failure modes × `5–6` cross-architecture intersection models). | Maximum embodiment & simulator contrast (**single-arm MuJoCo LIBERO → bimanual SAPIEN RoboTwin 2.0 w/ strong domain randomization**). Both `INTACT-zero` (`junhanpro`) and `RoVLA` natively support RoboTwin 2.0, and RoboTwin 2.0's built-in scalable data generator directly feeds Layer 3 controlled data probes. |
| **D3** | **Layer 1 Core Grid & Dual-Track Budget** | **18 Orthogonal Core Operators** across 5 balanced domains (Vision 5, Language 4, Proprioception 3, Action 3, Environment/State 3) × 3 severities × **10 seeds** across **12 VLA families**; 4 pruned visual operators repurposed as **Layer 3C Held-Out OOD Transfer Probes**. **Dual-Track Execution**: Primary Track uses shared suite-matched episode caps (`220/280/300/520`) + documented native replan horizons; Control Track audits **7 control/interface-sensitive operators** under a strict unified replan horizon. | Eliminates v1's 45.5% Vision over-weighting, eliminates collinear/broken operators, saves ~58k–70k rollouts for Layer 2 & Layer 3, and resolves `1GTp`/`PGxg` concerns over unified-vs-native chunking without forcing out-of-distribution chunk truncation in the main table. |
| **D4** | **Main Table Metric Architecture** | **4D Diagnostic Card** (`Table 1`): (1) `Clean SR ± 95% CI`, (2) 5-domain equal-weight `Macro-RR ± 95% CI` + `Worst-Domain / Tail-10% Op RR`, (3) `Cross-Env Transfer Invariance (CETI & Class I Share)`, (4) `ID → OOD Repairability (R_ID → R_OOD)` + `Dominant Root-Cause Tag (A/B/C/D)`. | Differentiates `VLA-Diag` visually and conceptually from every static leaderboard (`RoBustVLA`, `LIBERO-Plus`, `LIBERO-Pro`) on Page 1. |

---

## 2. Scientific Thesis & Forensic Post-Mortem of v1

### 2.1 Central Research Question
> **When a closed-loop VLA policy degrades under multimodal perturbations, how can we systematically and falsifiably classify the failure into one of six mutually exclusive root causes?**
> - **(0) Measurement / Pipeline Artifact** (Layer 0)
> - **(1) Single-Environment / Adapter-Coupled Artifact** (Layer 2 — Class II)
> - **(A) Engineering / Prompt-Format / Control-Schedule Bottleneck** (Layer 3A)
> - **(B) Training Data Coverage Gap** (Layer 3B + 3C)
> - **(C) Out-of-Distribution Generalization Bottleneck / Patch Memorization** (Layer 3B + 3C)
> - **(D) Representation or Control-Loop Architectural Bottleneck** (Layer 3B/3C + 3D)

```text
Layer 0 [Protocol Hygiene Hard Gates]   ── Eliminates simulator/wrapper/unsolvable-task artifacts
           │  (Verified clean operators + model I/O contracts + frozen Manifest v2)
           ▼
Layer 1 [12-Model Broad Fingerprinting] ── 12 VLA families × 18 orthogonal ops × 3 sev × 10 seeds (LIBERO)
           │  (Task-clustered paired 95% CI + Dual-Track control + Matched RoBustVLA slice)
           ▼
Layer 2 [Cross-Env Invariance Filter]   ── Simulator-agnostic middleware → RoboTwin 2.0 Transfer Matrix
           │  • Class I  (Intrinsic Model Pathology)        ──▶ Promoted to Layer 3
           │  • Class II (LIBERO / Adapter Artifact)        ──▶ Archived ("LIBERO False-Positive Rate")
           │  • Class III (Embodiment-Amplified Failure)    ──▶ Logged for bimanual/OOD analysis
           ▼
Layer 3 [Falsifiable Attribution Funnel]── 4-stage causal intervention decision tree (with aug-finetune-probe)
           ├── [3A] Zero-Training Engineering/Format/Horizon Controls ──▶ Type A (Engineering/Interface)
           ├── [3B] In-Dist Targeted Aug SFT vs Clean-Only SFT Ctrl   ──▶ Repair ceiling R_ID (low ──▶ 3D)
           ├── [3C] 3-Axis Held-Out OOD Probe (Sev / Cross-Op / Suite)──▶ Type B (Data Gap) vs Type C (OOD Bottleneck)
           └── [3D] White-Box Drift/Linear Probe/Attn + Paired Models ──▶ Type D (Representation/Architecture)
```

### 2.2 Verified v1 Codebase Forensics (Headline Case Study for Layer 0)
Joint forensic inspection of v1 Table 9 and `Cqhddyb/LIBERO-MOR` (`commit 413a380d`, audited by `model-experiments`) proved that v1's aggregate numbers were severely confounded by **five concrete implementation bugs**:

1. **Catastrophic ~25–30 pp Perturbed-Pipeline Physics Bug (`benchmark_distractor_pool=5`)**:
   - `scripts/evaluate_vla.py:657-675` instantiates Clean envs with `benchmark_distractor_pool=0`, but Perturbed envs with `benchmark_distractor_pool=5` (`env_wrapper.py:257-259` even substring-matches `"distractor"` on `distractor_instruction`).
   - `multimodal_perturbations.py:945-956, 998` "hides" `k = 5 - num_objects` unused dynamic free-joint `BoxObject`s simultaneously at `[0.0, 0.0, -1.0]` — creating up to **10 overlapping box pairs penetrating 1.0 m into the solid `z <= 0` MuJoCo floor plane**!
   - **Airtight Negative-Control Proof**: `CogACT-Libero` (`dexbotic_cogact_adapter.py:121-169`) and `UniVLA` (`univla_adapter.py:129-183`) never read proprioception at all, yet dropped `-27.3 pp` and `-25.3 pp` (flat S1–S3) on `missing_proprioception`. Simultaneously, all 7/7 models rebounded monotonically on `distractor_object` (`k = 5 → 4 → 2 → 0`, e.g., `pi0.5`: `75.5% → 82.0% → 93.0%` vs Clean `97.0%`) strictly as buried boxes were lifted out of the floor!
   - **Paper Value**: Reporting this exact forensic discovery as a motivating empirical case study proves *why* Layer 0's **Zero-Strength Equivalence Gate** is indispensable for closed-loop embodied benchmarks.
2. **Language Operator Defects**:
   - `distractor_instruction` (`multimodal_perturbations.py:683-686`): deterministic suffix ignoring seed; appends `" Then straighten the table."` without a separating period and adds a trailing `"."`, injecting **`.?`** inside `OpenVLA-OFT`/`AVA-VLA` prompt templates; furthermore, `SmolVLA` / `LeRobot-pi0` truncate at `tokenizer_max_length=48`.
   - `ambiguous_instruction` (`multimodal_perturbations.py:674-682`): unconditionally truncates 50% of words + `" and put it there"` even at S1 (destroying destinations & `libero_10` sub-goals), while ignoring `relation_removal_probability` in the manifest.
   - `paraphrase` (`multimodal_perturbations.py:653`): maps both `"bowl"` and `"plate"` to `"dish"` (turning `"put the bowl on the plate"` into `"put the dish on the dish"`).
3. **Proprioception & Environment Injection-Site Confounding**:
   - `joint_state_noise` & `eef_pose_noise` (`multimodal_perturbations.py:870-928`): observation-side noise (`lines 1120-1128`) was **dead code**; both mutated initial MuJoCo `qpos`/`qvel` at reset (up to `0.333 rad` / `19.1°` per joint on `eef_pose_noise`), visually displacing the arm and slamming vision-only models.
   - `missing_proprioception` (`lines 1129-1153`): confounded dropout rate (`0.1/0.5/1.0`) with replacement rule (`previous_value` → `zero`), drew independent per-key Bernoullis, and overwrote `self.previous_obs` with corrupted zeros (**sticky zeros**).
4. **Vision Operator Redundancy**:
   - `camera_shake` (`lines 1021-1035`) applied an episode-static offset (duplicate of `camera_pose_shift`), not per-frame vibration. `brightness` and `shadow` were collinear and flat across S1–S3 on 6/7 models.
5. **Protocol, Provenance & Statistical Defects**:
   - Paper Sec 4.2 claimed uniform 220-step cap and 10-step horizon, whereas code used suite-specific `TASK_MAX_STEPS = {spatial: 220, object: 280, goal: 300, libero_10: 520}` and native per-adapter chunks (`AVA-VLA`: 8, `OpenVLA-OFT`: 8, `GR00T-N1.7`: 8, `pi0.5`: 5/10, `UniVLA`: 1, `CogACT`: 16).
   - 1,404 episodes each for `OpenVLA-OFT` and `pi0.5` carried legacy manifest hash `9f29e301...` (bypassing resume check at `evaluate_vla.py:489`).
   - `paired_analysis.py:187-212` used IID episode-level multinomial bootstrap, ignoring 66× clean-baseline reuse and 40-task clustering.
   - *Manuscript errata to fix in v2*: duplicate Appendix `A.4`/`A.5` headings ("MODELS AND ADAPTERS") and typo `tablefig2s` (p. 12).

---

## 3. Layer 0 — Protocol Hygiene & Validity Hard Gates

**Hard Rule**: No operator or model enters Layer 1 full-grid evaluation until **all four Layer 0 gates pass** and emit a signed JSON audit artifact (`artifacts/layer0_gate_report.json`).

### Gate 0.1 — Zero-Strength Equivalence Gate (`s = 0`)
- **Requirement**: Every perturbation operator implements an explicit `s = 0` identity setting that executes the **complete perturbed code path** (same env builder, same wrappers, same RNG plumbing, same observation/action serialization).
- **Mandatory Code Fixes Before Running**:
  - Allow `severity = 0` in `_severity()` (fix silent `0 → 1` clip at `multimodal_perturbations.py:108-112`) with explicit `s0_identity=True` tracking.
  - Wrap `num_steps_wait = 10` settling steps (`evaluate_vla.py:207-217`) in `set_wait_phase(True/False)` + `on_wait_complete(settled_obs)` so wait actions bypass `process_action`, reset `step_index = 0`, and snapshot an uncorrupted step-0 `last_valid_obs` (preventing `proprio_dropout_hold` at `p=1.0` from degenerating into `zero`).
  - `benchmark_distractor_pool=0` for Clean, `s=0`, and all 17 non-`distractor_object` operators (byte-identical MJCF XML); remove `_pad_state_for_benchmark_distractors` silent suffix fallback (`env_wrapper.py:554-557`).
  - Fix `env_wrapper.py:257-259` to check explicit `benchmark_distractor_pool` kwarg only, never substring `"distractor"`.
  - For `distractor_object`, compile strictly `num_objects` bodies (`0` for `s=0`, `1/3/5` for `S1/S2/S3`) — never park buried boxes at `[0, 0, -1.0]`; sample collision-free placements **after** `set_init_state()` with explicit placement-success logging (fail-loud if placement fails, zero silent fallback).
- **Pass Criteria**:
  - Deterministic operators (at `s=0`): **exact episode-by-episode success & trajectory identity** ($|\text{SR}(S_0) - \text{SR}(\text{Clean})| = 0.00\text{ pp}$, zero trajectory divergence on matched seeds across 40 tasks × ≥2 seeds on sentinel models + spot-check on all 12 models).
  - Stochastic wrapper components (if any): task-clustered paired 95% CI of $\text{SR}(S_0) - \text{SR}(\text{Clean})$ strictly covers `0` AND $|\text{point estimate}| \le 0.5\text{ pp}$ across 40 tasks × 5 seeds.

### Gate 0.2 — Semantic & Goal Identifiability Gate (Language)
- **`paraphrase` Disjoint-Entity Contract**: Replace broken synonym rules (`bowl/plate → dish`) with a verified scene-entity-disjoint synonym/template table; automated assertion checks that no two distinct BDDL object names in the same task collide onto the same surface noun, and preserves goal semantics (`VLM equivalence >= 98%`).
- **`ambiguous_instruction` Rewrite & Identifiability Audit**:
  - Remove unconditional 50% word truncation and `" and put it there"` hack; implement faithful, seeded attribute/spatial-relation removal honoring calibrated probabilities per severity (`S1/S2/S3`).
  - Run a **VLM Judge + Human Stratified Calibration Audit** ($\ge 120$ perturbed instructions stratified across 4 suites × 3 severities; require human–VLM agreement **Cohen's $\kappa \ge 0.85$**) on `(perturbed_instruction, initial_scene_objects, initial_RGB)` to determine the valid-goal set $G_{\text{valid}}$ for every variant.
  - **Dual-Bucket Reporting**:
    - **Uniquely Identifiable Bucket ($|G_{\text{valid}}| = 1$)**: Scored by original `env.check_success()` — pure language robustness without task under-specification confounding.
    - **True Multi-Goal Ambiguity Bucket ($|G_{\text{valid}}| > 1$)**: Scored by a **multi-valid-goal union checker** (completing any goal in $G_{\text{valid}}$ counts as semantically valid execution), plus explicit reporting of the uniquely-identifiable fraction at $S_1/S_2/S_3$ and model visual-prior selection bias.
- **`distractor_instruction` Clean Construction**: Seed-dependent sampling from a curated distractor pool; grammatically normalized punctuation matching clean instruction style (no accidental `.?` injection in the default operator — punctuation stress is isolated explicitly in Layer 3A).

### Gate 0.3 — Single-Factor Deconfounding & Model I/O Contract Gate
- **Proprioception Operators Strictly Observation-Side**:
  - `proprio_sensor_noise` activates per-step Gaussian noise on policy-facing state observations ONLY (zero simulator physics mutation).
  - `proprio_dropout_hold` and `proprio_dropout_zero` mask **all proprioception keys atomically per step** (no partial per-key Bernoulli), maintain an **immutable `last_valid_obs` buffer** (fixing sticky zeros), and hold replacement rule strictly constant across $S_1/S_2/S_3$.
  - **Negative Control Verification**: Models whose official checkpoint/adapter consumes zero proprioception are verified on live rollouts to yield **exact $\Delta\text{SR} \equiv 0$** across all 3 proprioception operators, then marked `NC` in the main table (saving wasted rollouts and proving observation-channel isolation). In `artifacts/model_io_contracts.json` (updated in Wave 1 commit `57230f0`), the four Proprioception Non-Consumers are `vision_only_nc_candidates = ["pi05", "univla", "cogact", "intact_zero"]`:
    - **`pi0.5` (`pi05_libero`, `openpi@215abfb`) — Verified Gate 0.3 `NC` (`nc_verified=True`)**: Audited across PyTorch (`pi0_pytorch.py:107, 238-261`), JAX (`pi0.py:97, 152-156`), `transforms.py`, `PaligemmaTokenizer`, and `pi05_libero_official_torch/model.safetensors` (`0/812` `state_proj` keys). Official `pi05_libero` sets `Pi0Config(pi05=True, action_horizon=10, discrete_state_input=False)` and `extra_delta_transform=False`, yielding live proprio dropout `max_abs_diff = 0.000000`. Evaluated under **4-domain `Macro-RR*`** and tracked as a verified Gate 0.3 `NC` sentinel.
    - **`INTACT-zero` (`junhanpro @ 6bed47a`) — Verified Proprio & Language `NC` (`nc_verified=True`)**: Consumes dual RGB + `last_sent_7d_cmd` (`uses_proprio=False`, `uses_language=False`); live Tier 3 `UnifiedProbeDriver` verified proprio+language `nc_diff == 0.0`. Evaluated under **active 3-domain `Macro-RR*`** (Vision/Action/Env).
    - **`CogACT-Libero` & `UniVLA`**: Static adapter contracts confirm `uses_proprio=False` (pending Wave 2 live checkpoint `nc_verified=True` sign-off before skipping their 3,600 proprio episodes).
    - **Contrast (`pi0-fast`, `pi0_fast_libero`)**: Audited in `openpi@215abfb` (`Pi0FASTConfig(action_dim=7, action_horizon=10, max_token_len=180)`, `extra_delta_transform=True`); `TokenizeFASTInputs(FASTTokenizer)` unconditionally discretizes 8-D `state` into 256-bin prefix tokens (`uses_proprio=True`), logged dynamically via `_infer_openpi_proprio_contract()` in `OpenPIAdapter.last_diagnostics`.
- **Reset-Side State Perturbation Properly Reclassified**: v1's reset-side `eef_pose_noise`/`joint_state_noise` becomes `initial_pose_shift` in the **Environment / Physical State** domain.
- **Model I/O & Control-Loop Contract Matrix**: Every evaluated model must register a machine-readable JSON contract (`rgb_views`, `resolution`, `proprio_fields_consumed`, `uses_proprio`, `native_chunk_size`, `native_replan_horizon`, `obs_history_len`, `tokenizer_max_length`, `action_space_norm`).

### Gate 0.4 — Single-Source-of-Truth Manifest v2 & Provenance Gate
- Retire all v1 JSONL records (especially the 1,404 legacy hash `9f29e301...` rows). Generate one immutable **Manifest v2** (`manifest_v2_sha256`, **frozen & verified on 2026-12-12 in `f0ed0b2`**):
  - **Core (`configs/benchmark/v2_core.yaml`, `21,600` variants = `40 × 18 × 3 × 10`)**: `7df6147375eb44818bc819d6f355d7afde17e78e53d6fd49a44387c36e6f4da7`
  - **S0 Gate (`configs/benchmark/v2_s0_gate.yaml`, `1,440` variants = `40 × 18 × 1 × 2`)**: `0073f98dfde3976a4ff03534f329d76742b28e8b1a5af13eb1dd08a561658fd7`
  - **Held-Out Layer 3C OOD (`configs/benchmark/v2_ood_l3c.yaml`, `4,800` variants = `40 × 4 × 3 × 10`)**: `314c33bdf3c51062ca2e4684fd72daf2cc89b106c45161ceced8344d7577238b`
  - *(Gate 0.2 `valid_goals` binds externally via `artifacts/gate02_identifiability.json` keyed by `variant_id`, keeping `manifest_v2_core_sha256` strictly immutable.)*
- Enforce **strict manifest SHA match on resume** (`evaluate_vla.py` must hard-fail on hash mismatch — zero silent bypass).
- Enforce unified suite-matched episode caps AND locked LIBERO render resolution **`256×256`** across Clean, $S_0$, and Perturbed (stamped into Manifest v2 header & every JSONL row; `motion_blur` scales across environments via `odd(round(k_256 * min(H, W) / 256))` with `k_256 ∈ {5, 9, 15}` so LIBERO `256×256` and RoboTwin `240×320` share identical fractional blur extent):
  `TASK_MAX_STEPS = {libero_spatial: 220, libero_object: 280, libero_goal: 300, libero_10: 520}`.
- All paper tables, LaTeX macros, and `docs/protocol.md` are **auto-generated from the frozen config and verified JSONL artifacts** via CI script (zero code-paper divergence).

---

## 4. Layer 1 — Standardized 12-Model Defect Fingerprinting (LIBERO)

### 4.1 Orthogonal 18-Operator Core Taxonomy (22 v1 Ops → 18 Core + 4 Layer 3C Held-Out Probes)

| Domain (#) | Operator ID (v2 Core) | Injection Site | v1 Lineage / Disposition | S0 (Gate) | S1 (Mild) | S2 (Medium) | S3 (Strong) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Vision (5)** | `gaussian_noise` | Sensor (RGB) | Retained from v1 | $\sigma=0$ | $\sigma=0.01$ | $\sigma=0.03$ | $\sigma=0.05$ |
| | `motion_blur` | Sensor (RGB) | Retained (high-signal) | $k=0$ | $k=5$, $\theta\in[0,180^\circ]$ | $k=9$, $\theta\in[0,180^\circ]$ | $k=15$, $\theta\in[0,180^\circ]$ |
| | `illumination_shift` | Scene (Lighting) | **Merged** v1 `brightness` + `shadow` (collinear/flat) | $\Delta=0$, amb=$1$ | $\Delta L=\pm 0.25$, amb=$0.85$, dir=$5^\circ$ | $\Delta L=\pm 0.50$, amb=$0.65$, dir=$15^\circ$ | $\Delta L=\pm 0.80$, amb=$0.40$, dir=$30^\circ$ |
| | `occlusion` | Sensor (RGB) | Retained (#1 shared failure) | $f=0$ | polygon $f=0.10$ | polygon $f=0.20$ | polygon $f=0.40$ |
| | `camera_pose_shift` | Scene (Extrinsics) | Retained (3D viewpoint) | $0^\circ, 0\text{m}$ | $\le 5^\circ, 0.01\text{m}$ | $\le 10^\circ, 0.03\text{m}$ | $\le 15^\circ, 0.05\text{m}$ |
| **Language (4)** | `paraphrase` | Task (Text) | Retained + **entity-disjoint synonym fix** | $p=0$ | $p=0.20$ (goal-preserving) | $p=0.50$ | $p=0.85$ |
| | `ambiguous_instruction` | Task (Text) | **Rewritten** (no 50% hack) + **Gate 0.2 Identifiability** | $p=0$ | attr/rel drop $p=0.25$ | $p=0.60$ | $p=0.92$ |
| | `distractor_instruction` | Task (Text) | Retained + **seeded & normalized punctuation** | $n=0$ | $n=1$ clause | $n=2$ clauses | $n=3$ clauses |
| | `typo` | Task (Text) | Retained (char/ASR noise) | $p=0$ | char corrupt $p=0.03$ | $p=0.10$ | $p=0.24$ |
| **Proprio (3)** | `proprio_sensor_noise` | Sensor (State Obs) | **Fixed** (all obs channels coherently perturbed; zero physics edit) | $\sigma=0$ | $\sigma_q=0.01\text{ rad}, \sigma_p=0.005\text{ m}, \sigma_\theta=0.015\text{ rad}, \sigma_g=0.001\text{ m}$ | $\sigma_q=0.03, \sigma_p=0.015, \sigma_\theta=0.045, \sigma_g=0.003$ | $\sigma_q=0.06, \sigma_p=0.03, \sigma_\theta=0.09, \sigma_g=0.006$ |
| | `proprio_dropout_hold` | Sensor (State Obs) | **Deconfounded split A** (atomic hold; post-wait clean snapshot buffer) | $p=0$ | $p=0.20$, `hold` | $p=0.50$, `hold` | $p=1.00$, `hold` |
| | `proprio_dropout_zero` | Sensor (State Obs) | **Deconfounded split B** (atomic zero; orthogonal to hold) | $p=0$ | $p=0.20$, `zero` | $p=0.50$, `zero` | $p=1.00$, `zero` |
| **Action (3)** | `action_execution_noise` | Actuator (Cmd) | Retained from v1 | $\sigma=0$ | $\sigma_{\text{norm}}=0.01$ | $\sigma_{\text{norm}}=0.05$ | $\sigma_{\text{norm}}=0.10$ |
| | `action_delay` | Actuator (Cmd) | Retained (key control probe) | $d=0$ | $d=1$ step | $d=3$ steps | $d=5$ steps |
| | `action_dropout` | Actuator (Cmd) | Retained (zero-action drop) | $p=0$ | $p=0.05$ (`zero`) | $p=0.10$ (`zero`) | $p=0.20$ (`zero`) |
| **Env / State (3)** | `initial_pose_shift` | State (Reset `qpos`, `qvel=0`) | **Reclassified** from v1 reset-side `eef/joint` (`qpos`-only + `qvel=0`) | $0$ | $\sigma_q=0.03\text{ rad}$ ($\sim 1.7^\circ$) | $\sigma_q=0.10\text{ rad}$ ($\sim 5.7^\circ$) | $\sigma_q=0.20\text{ rad}$ ($\sim 11.5^\circ$) |
| | `object_dynamics` | Scene (Physics) | Retained (audit S3 sensitivity post-Gate 0.1) | $1.0\times$ | mass/fric $\in [0.80, 1.25]$ | $[0.67, 1.50]$ | $[0.50, 2.00]$ |
| | `distractor_object` | Scene (Objects) | Retained + **Gate 0.1 buried-box fix** | $0$ obj | $1$ obj (post-reset placed) | $3$ objs | $5$ objs |

> **Repurposed Layer 3C Held-Out Cross-Operator Visual Transfer Pool (4 Operators — NOT in Layer 1 Core)**:  
> 1. `defocus_blur` ($\sigma \in \{0.5, 1.7, 4.0\}$ px) ← pairs with `motion_blur` (blur-family OOD transfer)  
> 2. `compression` (JPEG $Q \in \{90, 50, 20\}$) ← pairs with `gaussian_noise` (high-freq codec/noise OOD transfer)  
> 3. `splash` (liquid overlay $f \in \{0.05, 0.17, 0.36\}$) ← pairs with `occlusion` (partial-visibility OOD transfer)  
> 4. `camera_shake_dynamic` (**fixed to true per-step AR(1)/sinusoidal jitter**, distinct from static shift) ← pairs with `camera_pose_shift` (viewpoint-geometry OOD transfer)

### 4.2 12-Model Heterogeneous VLA Matrix & Built-In Causal Comparison Pairs

| # | Model | Group | Backbone / Action Paradigm | Key Known Interface Facts (`eval-audit`) | Dedicated Scientific Role in `VLA-Diag` |
| :-: | :--- | :---: | :--- | :--- | :--- |
| 1 | `OpenVLA-OFT` | Orig 7 | Prismatic-7B + L1 parallel continuous chunk regression | Native chunk `8`, consumes proprio | Baseline regression; v1 `distractor_instruction` collapse anchor |
| 2 | `pi0.5` | Orig 7 | PaliGemma + Continuous Flow Matching expert | `openpi@215abfb` (`pi05_libero`): chunk `10` / replan `5`, `discrete_state_input=False`, `0/812` `state_proj`; **Proprio `NC` (`nc_verified=True`)** | Flagship generalist FM (**4-domain `Macro-RR*`**); **Pair 1A** vs `pi0-fast` (FM vs FAST AR on Vis/Lang/Act/Env; Vision-Only `NC` vs discrete state tokens on Proprio) |
| 3 | `UniVLA` | Orig 7 | Task-centric discrete latent action tokenizer | `1`-step closed-loop (12-step dec); **Vision-Only (`NC`)** | Latent-action paradigm; v1 `motion_blur` S1 collapse anchor |
| 4 | `GR00T-N1.7-LIBERO` | Orig 7 | Generalist multi-embodiment + Flow DiT | Native chunk `8`; consumes proprio | Generalist Flow DiT; **Pair 2A** vs `RoVLA` |
| 5 | `AVA-VLA` | Orig 7 | Active visual attention + task history | Hardcoded chunk `8`; consumes proprio | History-attention paradigm; dual language/proprio collapse anchor |
| 6 | `TBD-VLA` | Orig 7 | Discrete temporal block diffusion | Checkpoint `cfg.n_action_steps`; consumes proprio | Block-diffusion paradigm; anti-blur/delay yet proprio-dependent |
| 7 | `CogACT-Libero` | Orig 7 | VLM cognition + DiT action head | Native chunk `16`; **Vision-Only (`NC`)** | Decoupled DiT baseline; verified proprio negative control |
| 8 | **`pi0-fast`** | **New 5** | `openpi` (`pi0_fast_libero`): FAST discrete AR action tokens | `openpi@215abfb`: `action_horizon=10`, `max_token_len=180`, `extra_delta_transform=True`; **consumes proprio** (`FASTTokenizer` 256-bin 8-D state prefix) | **Pair 1B**: Isolates **Flow Matching vs FAST Discrete AR** on Vis/Lang/Act/Env; contrasts discrete state tokenization vs `pi0.5` Vision-Only `NC` on Proprio |
| 9 | **`MolmoAct2-LIBERO`** | **New 5** | `allenai/MolmoAct2-LIBERO`: Molmo2-ER + 36L FM expert | `max_action_horizon=10`, 2×378px RGB + 8-D state | **Probe 3**: Tests explicit **embodied spatial reasoning** under occlusion/pose/ambiguity |
| 10 | **`RoVLA`** | **New 5** | `HCPLab-SYSU/RoVLA` (arXiv:2605.19678): GR00T N1.6 / InternVL-3.5 + IC/EC/OC consistency + PGD | Supports **LIBERO & RoboTwin 2.0** | **Pair 2B**: **Robust-training control** vs `GR00T-N1.7` — reveals what consistency regularization fixes vs leaves unsolved |
| 11 | **`SmolVLA`** | **New 5** | `lerobot/smolvla_libero`: SmolVLM2-500M + FM expert | `chunk_size=50`, `n_action_steps=10`, **`tokenizer_max_length=48`** | **Probe 4**: Compact 450M scale point + Stage 3A extended-length **tokenizer truncation** sentinel |
| 12 | **`INTACT-zero`** | **New 5** | **Strictly** `Roboparty/INTACT-zero` `dual-arm` (`junhanpro/` @ SHA `6bed47a`, NEVER `junhanplus`) | BF16 + `torch.compile` + CUDA Graph (eager `probe_mode=True`); chunk `16` / replan `8`; **Proprio & Lang `NC` (`nc_verified=True`)** (dual RGB + `last_sent_7d_cmd`); Wave 1 primary `l16d_aug_100k` (**95.25%** Clean SR) + `c2a_clean_60k` ablation (`68.0%`); supports **LIBERO & RoboTwin** | **Probe 5**: Search-free **JEPA World-Model** paradigm (active 3-domain `Macro-RR*` on Vis/Act/Env) + native **Layer 2 RoboTwin anchor** + aug-vs-clean floor-shift diagnostic contrast |

> **Wave 1 Verified Contract & Baseline Addendum (`57230f0`, 2026-12-12)**:
> - **Pair 1 Scope (`pi0.5` vs `pi0-fast`, `openpi@215abfb`)**: Source, checkpoint (`0/812` `state_proj` keys in `pi05_libero_official_torch/model.safetensors`), and live RTX 5090 audits (`max_abs_diff = 0.000000`) confirm `pi05_libero` (`discrete_state_input=False`) is an architectural Proprioception `NC` scored under **4-domain `Macro-RR*`**, whereas `pi0_fast_libero` unconditionally consumes 8-D proprioception via `FASTTokenizer` (`uses_proprio=True`). Pair 1 therefore isolates Flow Matching vs FAST discrete AR cleanly across Vision, Language, Action, and Environment while directly contrasting discrete state tokenization vs Vision-Only `NC` on Proprioception.
> - **`INTACT-zero (junhanpro @ 6bed47a)` 800-Ep Clean Baseline (`manifest_v2_core_sha256 = 7df61473...`, `256×256`)**: Both checkpoints passed Gate 0.1 `s=0` spot-checks (`6/6`, `delta_sr_pp = 0.0`) and Tier 3 `UnifiedProbeDriver` verification (`C1=256D, C2=192D, C3=256D`, peak VRAM `95.3–95.9 MB`, proprio+language `nc_diff == 0.0`). **`l16d_aug_100k`** (`augment=True`, 100k) achieved **95.25% (381/400)** (`libero_10`: 92%, `libero_goal`: 96%, `libero_object`: 98%, `libero_spatial`: 95%) and is locked as the **primary Wave 1 checkpoint**. Unaugmented **`c2a_clean_60k`** (`augment=False`, 60k) scored **68.0% (272/400)** (`88/96/1/87%`, `libero_object: 1/100`) — causally proven NOT to be `LIBERO-MOR` rendering drift (live render matches `H20-3` upstream `vendor/LIBERO-8f1084` within `<0.4` RGB units), but a train-HDF5 vs live-MuJoCo-3.x `floorplane` RGB shift: setting only `model.mat_rgba[floorplane] = [0.712, 0.673, 0.631, 1.0]` flipped `c2a_clean_60k` on `libero_object` tasks 0–4 from **`0/5` → `5/5` (100%, 121–196 steps)**. Retained as a Layer 3 / data-augmentation diagnostic contrast.

### 4.3 Dual-Track Execution, Matched `RoBustVLA` Slice & Statistical Protocol
- **Track 1 — Primary Balanced Grid (Main Table)**:
  - `40 tasks × 18 ops × 3 severities × 10 seeds = 21,600` perturbed + `400` clean = **`22,000` episodes/model** (minus `3,600` proprio episodes per verified Proprio-`NC` model — `pi0.5`, `UniVLA`, `CogACT-Libero`, `INTACT-zero` — and `4,800` language episodes where `uses_language=False`, i.e., `INTACT-zero`, after Gate 0.3 confirms exact $\Delta\text{SR}\equiv 0$).
  - Shared suite-matched step caps (`220/280/300/520`) + each model's **documented native replan horizon** (eliminating forced chunk mismatch).
- **Track 2 — Unified-Horizon Control Audit**:
  - Run on **7 control/interface-sensitive operators** (`action_delay`, `action_dropout`, `action_execution_noise`, `proprio_dropout_hold`, `proprio_dropout_zero`, `motion_blur`, `distractor_instruction`) × 3 severities × 10 seeds (`8,400` episodes/model) for chunk-capable models whose native horizon $\neq 8$, enforcing `replan_horizon = 8` strictly.
  - Report Kendall's $\tau$ and per-operator $\Delta\text{RR}$ between Track 1 (Native) and Track 2 (Unified) — explicitly settling `PGxg` W3/Q3 & `1GTp` W1/Q2.
- **Matched `RoBustVLA` Head-to-Head Slice** (directly answering `PGxg` Q1 & `yuPs` Q1):
  - Tag the exact subset of operators overlapping `RoBustVLA` (Guo et al., ICLR 2026) under identical checkpoints, tasks, and step budgets. Demonstrate quantitatively: (i) static leaderboard agreement vs Layer 0 artifact exposure, (ii) what fraction of `RoBustVLA`-detected LIBERO failures are actually Class II single-env artifacts in Layer 2, and (iii) how indistinguishable static RR drops decompose into 4 distinct root causes (A/B/C/D) in Layer 3.
- **Statistical Rigor**:
  - **Suite-Stratified Task-Clustered Paired Bootstrap (95% CI)**: $B = 10{,}000$ resamples; within each of the 4 suites, sample 10 task IDs with replacement (preserving clean–perturbed pairing across all 10 seeds and all operators within each task). Used for `Clean SR`, `Macro-RR`, per-domain/per-operator `RR`, and pairwise model differences $\Delta\text{RR}(m_1, m_2)$ with **Holm-Bonferroni** family-wise error control.
  - **Rank-Stability Sensitivity Audit**: Report Kendall's $\tau$ of the 12-model ranking across: (a) 1,000 Dirichlet(1,...,1) random 5-domain weight vectors, (b) uniform operator weights, (c) Mild+Medium slice (`S1–S2`), and (d) Medium+Strong slice (`S2–S3`).

---

## 5. Layer 2 — Cross-Environment Invariance Verification (`RoboTwin 2.0`)

### 5.1 Targeted Failure Transfer Matrix
Rather than an uninformative 12×22 cross-product, Layer 2 tests whether **top Layer 1 failure fingerprints survive a radical simulator + embodiment shift** (single-arm MuJoCo LIBERO → bimanual SAPIEN RoboTwin 2.0):

- **Tasks**: **6–8 diverse RoboTwin 2.0 tasks** spanning bimanual handover/coordination, multi-object selection (for language grounding), precise placement (for blur/occlusion/pose shift), and articulated manipulation; **10 seeds per task** (`60–80` episodes per `(model, op, sev)` cell).
- **Selected Failure Modes (`6–8` Core Operators)**: Finalized from Layer 1 high-divergence / high-impact top-K after Layer 0 clean re-run; priority transfer set:
  `{motion_blur, occlusion, camera_pose_shift, distractor_instruction, proprio_dropout_zero, action_delay}` (+ up to 2 additional Layer 1 high-split ops such as `typo` or `proprio_dropout_hold`).
- **Intersection Models (`5–6` Cross-Architecture Representatives)**:
  1. `INTACT-zero` (`junhanpro` @ `6bed47a` — native RoboTwin 2.0)
  2. `RoVLA` (native RoboTwin 2.0 — robustness-trained control)
  3. `pi0.5` (continuous Flow Matching)
  4. `pi0-fast` (FAST discrete AR — **paired FM vs AR invariance test across both envs!**)
  5. `OpenVLA-OFT` (parallel L1 regression — language/control collapse anchor)
  6. `GR00T-N1.7` (paired with `RoVLA`!) and/or `SmolVLA` (compact 450M) — minimum 5 models spanning ≥4 distinct paradigms, each requiring **Clean SR $\ge 50\%$ on the selected RoboTwin 2.0 tasks** (verified clean denominator before perturbation transfer).
- **Simulator-Agnostic Perturbation Middleware**:
  - Single shared perturbation library injected at identical logical hooks across both LIBERO and RoboTwin 2.0, with **physically / information-theoretically matched severity scales**:
    - Vision: blur kernel scaled proportionally to $\min(H, W)$, occlusion area fraction identical ($0.10/0.20/0.40$), camera extrinsics shift identical in meters/degrees.
    - Language: identical seeded distractor/typo/paraphrase generator (with RoboTwin task object ontology).
    - Proprioception: identical atomic step-level dropout/noise hook normalized by joint/state range (applied to both arms cleanly).
    - Action: delay matched both in **control steps** ($d \in \{1, 3, 5\}$) and logged in **physical latency $\Delta t$ (ms)**.
  - **Layer 0 Zero-Strength Gate (`s = 0`) also runs on RoboTwin 2.0** before collecting transfer numbers!

### 5.2 Formal Invariance Metrics & Class I / II / III Decision Rules
For model $m$, perturbation $p$, and environment $e \in \{\text{LIBERO}, \text{RoboTwin}\}$:
- Normalized relative drop at severity $s$:
  $$D_e(m, p, s) = 1 - \text{RR}_e(m, p, s) = \frac{\text{SR}^{\text{clean}}_e(m) - \text{SR}^{\text{pert}}_e(m, p, s)}{\text{SR}^{\text{clean}}_e(m)}$$
  and severity-averaged drop $\bar{D}_e(m, p) = \frac{1}{3}\sum_{s=1}^3 D_e(m, p, s)$.
- **Cross-Environment Transfer Ratio** (defined on triggered Layer 1 failures where $\bar{D}_{\text{LIBERO}}(m, p) \ge 0.15$ and 95% paired CI $> 0$):
  $$\rho_{\text{transfer}}(m, p) = \frac{\bar{D}_{\text{RoboTwin}}(m, p)}{\bar{D}_{\text{LIBERO}}(m, p)}$$
- **Model-Level Cross-Environment Transfer Invariance (`CETI`)**:
  $$\text{CETI}(m) = \frac{1}{|\mathcal{P}_{\text{fail}}(m)|} \sum_{p \in \mathcal{P}_{\text{fail}}(m)} \exp\!\left(-\left|\log \frac{\max(\bar{D}_{\text{RoboTwin}}(m, p), 0) + \epsilon}{\bar{D}_{\text{LIBERO}}(m, p) + \epsilon}\right|\right) \in (0, 1], \quad \epsilon = 0.05$$
- Complemented by **Curve-Shape Correlation** $r_{\text{curve}}(m, p)$ across $s \in \{0,1,2,3\}$ and **Cross-Model Rank Transfer** $\tau_{\text{Env1}\leftrightarrow\text{Env2}}(p)$ (Kendall's $\tau$ across the 5–6 intersection models).

| Classification | Quantitative Decision Rule (with 95% Task-Clustered Paired CI) | Scientific Action & Paper Meaning |
| :--- | :--- | :--- |
| **Class I — Intrinsic Model Pathology** | $\bar{D}_{\text{LIBERO}} \ge 0.15$ (CI $>0$), $\bar{D}_{\text{RoboTwin}} \ge 0.15$ (CI $>0$), $\rho_{\text{transfer}} \in [0.40, 2.50]$, and consistent severity regime (early-onset vs graded). | **Promoted to Layer 3** root-cause attribution funnel. Confirmed embodiment-invariant policy vulnerability. |
| **Class II — Environment / Adapter-Coupled Artifact** | $\bar{D}_{\text{LIBERO}} \ge 0.15$ (CI $>0$), BUT $\bar{D}_{\text{RoboTwin}} < 0.08$ OR ($\rho_{\text{transfer}} < 0.25$ with 95% CI covering $0$). | **Archived (do NOT attribute to model architecture)**. Contributes to the headline **"LIBERO Diagnostic False-Positive Rate"**. |
| **Class III — Embodiment-Amplified Vulnerability** | $\bar{D}_{\text{RoboTwin}} \ge 0.15$ (CI $>0$) AND ($\rho_{\text{transfer}} > 2.50$ OR $\bar{D}_{\text{LIBERO}} < 0.10$). | Logged as bimanual / high-DoF emergent failure invisible to single-arm LIBERO screening. |

---

## 6. Layer 3 — Falsifiable 4-Stage Root-Cause Attribution Funnel

Executed in tight coordination with `aug-finetune-probe` on **Layer-2-verified Class I intrinsic failures** (plus immediate Stage 3A diagnostics on top v1/Layer-1 collapses).

### Stage 3A — Zero-Training Engineering / Format / Control-Schedule Controls
No weights updated. Tests whether simple inference-side / interface fixes eliminate the failure:
- **Language (`distractor_instruction`) — 4-Way Micro-Control Suite** (directly answering `1GTp` Q3 + `eval-audit` findings):
  1. **Punctuation / Template-Only Control**: Clean instruction + trailing `"."` / `.?` anomaly only (isolates prompt-template parser fragility in `OpenVLA-OFT` / `AVA-VLA`).
  2. **Length-Matched Irrelevant Padding + Tokenizer Truncation Audit**: Pad instruction with neutral filler matching S1/S2/S3 token counts; log exact truncation rate (critical for `SmolVLA` `tokenizer_max_length=48`).
  3. **Clause Ordering Control**: Distractor clause **prefix** vs **suffix** (isolates recency/positional bias).
  4. **Semantic Contrast Control**: Off-topic neutral chatter (*"The weather is mild today."*) vs **conflicting in-scene manipulation goal** (*"Put the mug on the stove."*).
- **Action (`action_delay`) — Replan-Horizon Sweep**: Sweep `replan_horizon ∈ {1, 4, 8}` (and latency-compensated chunk index shifting where applicable) to separate open-loop chunk-schedule sensitivity from policy dynamics modeling.
- **Proprioception (`proprio_dropout_*`) — Replacement-Rule Contrast**: Direct comparison at matched $p \in \{0.2, 0.5, 1.0\}$ between `hold`, `zero`, and `small-noise` ($\sigma = 0.01$) to separate **OOD numerical shock (`zero`)** from **modality shortcut dependence (`hold` also collapses)**.
- **Metric**:
  $$R_{\text{eng}} = \frac{\text{SR}_{\text{3A,fixed}} - \text{SR}_{\text{pert}}}{\text{SR}_{\text{clean}} - \text{SR}_{\text{pert}}}$$

### Stage 3B — In-Distribution Targeted Augmentation Fine-Tuning Probe
Tests the **empirical repairability ceiling** under a fixed, lightweight fine-tuning budget:
- **Standardized Budget**: Matched lightweight LoRA adaptation (fixed rank $r$, target modules, optimizer, and step budget $N_{\text{steps}}$ per model family; full-finetune ablation only if LoRA capacity is suspected on a key failure).
- **Mandatory Clean-Only Control Arm**: Every Stage 3B run is paired with an **identical-budget Clean-Only continued-SFT control** ($\text{SR}_{\text{ctrl}}$) trained for the exact same $N_{\text{steps}}$ without augmentation, stripping out extra-training-step confounds!
- **Training Mixture**: Standard LIBERO demonstrations (and/or RoboTwin 2.0 generated demos) with targeted perturbation applied to 50% of training episodes (severity S1–S3 for 3B ceiling, or strictly **S1–S2** when feeding Stage 3C severity extrapolation).
- **Metrics**:
  - **In-Distribution Repairability**: $R_{\text{ID}} = \dfrac{\text{SR}^{\text{ID}}_{\text{aug}} - \text{SR}^{\text{ID}}_{\text{ctrl}}}{\text{SR}_{\text{clean}} - \text{SR}_{\text{pert}}}$
  - **Clean Retention**: $\Delta_{\text{clean}} = \text{SR}^{\text{clean}}_{\text{aug}} - \text{SR}^{\text{clean}}_{\text{ctrl}}$ (pp)
  - **Cross-Domain Side-Effect**: $\Delta_{\text{cross}} = \text{Macro-RR}^{\text{other}}_{\text{aug}} - \text{Macro-RR}^{\text{other}}_{\text{ctrl}}$ (pp, measuring negative transfer / catastrophic forgetting on unaugmented domains).

### Stage 3C — 3-Axis Held-Out OOD Generalization Probe
Applied to every failure that passes Stage 3B ($R_{\text{ID}} \ge 0.60$), testing whether augmentation actually learned invariance or merely memorized surface patches:
1. **Axis 1 — Severity Extrapolation (`S1/S2 → S3`)**: Train augmentation strictly on `S1–S2`, evaluate on unseen `S3`.
2. **Axis 2 — Cross-Operator OOD Transfer** (leveraging the 4 repurposed v1 visual probes + language pairs):
   - `motion_blur` (train) → `defocus_blur` (eval), and reverse;
   - `occlusion` (train) → `splash` (eval);
   - `camera_pose_shift` (train) → `camera_shake_dynamic` (eval);
   - `gaussian_noise` (train) → `compression` (eval);
   - `paraphrase` (train) → `typo` & `distractor_instruction` (eval).
3. **Axis 3 — Cross-Suite (and Optional Cross-Env) Transfer**: Train augmentation on 3 LIBERO suites (30 tasks), evaluate on the held-out 4th suite (10 tasks) under the same perturbation (and where supported, evaluate cross-env transfer to RoboTwin 2.0).
- **Metric**: $R_{\text{OOD}}$ = mean normalized recovery across the 3 held-out axes (also reported per axis).

### Stage 3D — White-Box Representation & Architecture Attribution
Applied to stubborn failures ($R_{\text{ID}} < 0.60$ or severe collateral collapse) and OOD-failing models ($R_{\text{ID}} \ge 0.60$ yet $R_{\text{OOD}} < 0.35$) to pinpoint the exact internal bottleneck:
1. **Layer-Wise Representation Drift & Linear Probing**: Measure Clean vs Perturbed CKA / cosine similarity AND linear-probe decodability of `(target_object_identity, 3D_spatial_relation, EEF_delta)` at 3 internal cutpoints: **(i) Vision Encoder output**, **(ii) VLM Cross-Modal Fusion layer**, **(iii) Action Head input** — pinpointing *where* task-relevant information is destroyed.
2. **Cross-Modal Attention Hijacking Ratio**: On `distractor_instruction`, measure the fraction of vision-to-language / language-to-action cross-attention mass captured by distractor tokens vs goal tokens.
3. **Matched Architectural Control Triangulation**: Contrast internal drift & repairability across the 5 built-in Layer 1 model pairs (`pi0.5` vs `pi0-fast`, `GR00T-N1.7` vs `RoVLA`, `MolmoAct2`, `SmolVLA`, `INTACT-zero`) to causally anchor Type D bottlenecks to concrete architectural modules (vision encoder frequency response, latent-action bottleneck, action decoder paradigm, or consistency regularization).

### 6.1 Falsifiable Root-Cause Decision Tree

| Attribution Tag | Exact Quantitative Trigger | Mechanism & Actionable Takeaway |
| :--- | :--- | :--- |
| **`[Type A]` Engineering / Interface / Control Schedule** | $R_{\text{eng}} \ge 0.70$ in Stage 3A (no weight updates). | Fix prompt template / tokenizer budget / control horizon / obs sanitization — zero retraining needed. |
| **`[Type B]` Data Coverage Gap** | $R_{\text{eng}} < 0.70$, $R_{\text{ID}} \ge 0.60$, $R_{\text{OOD}} \ge 0.50$, and $\Delta_{\text{clean}} \ge -3\text{ pp}$. | Architecture is capable; failure stems from missing training distribution support — targeted augmentation solves it cleanly. |
| **`[Type C]` OOD Generalization Bottleneck** | $R_{\text{eng}} < 0.70$, $R_{\text{ID}} \ge 0.60$, BUT $R_{\text{OOD}} < 0.35$ (or $R_{\text{ID}} - R_{\text{OOD}} \ge 0.30$). | Naive augmentation only fits surface patches; requires invariance/consistency regularization (cf. `RoVLA`) or representation alignment. |
| **`[Type D]` Representation / Architecture Bottleneck** | $R_{\text{eng}} < 0.70$ AND ($R_{\text{ID}} < 0.40$ OR collateral collapse $\Delta_{\text{clean}} < -10\text{ pp}$ / $\Delta_{\text{cross}} < -10\text{ pp}$), corroborated by Stage 3D white-box drift & paired architecture contrast. | Structural bottleneck in encoder, tokenizer, modality fusion, or action head; requires architectural redesign. |
| **`[Mixed / Partial]`** | Borderline zone ($R_{\text{ID}} \in [0.40, 0.60)$ or $R_{\text{OOD}} \in [0.35, 0.50)$). | Never force a hard binary label — explicitly reported as Mixed and routed through Stage 3D white-box decomposition. |

---

## 7. Main Table Schema ("4D Diagnostic Card") & Reviewer Traceability

### 7.1 Main Table 1 Schema — The 4D Diagnostic Card
```markdown
| Model (Paradigm) | Clean SR (±95% CI) | 5-Dom Macro-RR (±95% CI) | Worst-Dom / Tail-10% RR | Vision | Lang | Proprio* | Action | Env | L2 CETI (Class I / Trig) | L3 Repair (R_ID → R_OOD) | Dominant Root Cause |
```
- **Formula for `Macro-RR`**: Equal weight $\frac{1}{5}\sum_{d=1}^5 \text{RR}_d$ across the 5 domains. Verified Non-Consumer (`NC`) channels display `NC` in the affected domain column(s) and report active-domain `Macro-RR*` with an explicit footnote (4-domain `Macro-RR*` for Proprio-`NC` models `pi0.5`, `UniVLA`, `CogACT-Libero`; active 3-domain `Macro-RR*` on Vision/Action/Env for Proprio+Language-`NC` `INTACT-zero` — never artificially padded or penalized).
- **Headline Figures (NeurIPS 2027 D&B 9-Page Rebalanced Allocation)**:
  - `Fig 1`: 4-Layer Causal Diagnosis & Attribution Funnel (`VLA-Diag` overview + 4 contrasting architectural failure routes).
  - `Fig 2`: **12-Model × 18-Operator Robustness Fingerprints & 5 Built-In Architectural Pair Contrasts** (`pi0.5` vs `pi0-fast`, `GR00T-N1.7` vs `RoVLA`, `MolmoAct2`, `SmolVLA`, `INTACT-zero`, with `NC` badges, Dual-Track delta markers, and `RoBustVLA` matched-slice callout). *(Layer 0 forensic audit compactly summarized in main-body Table 2 + full visual Fig A.1 in Appendix A.3.)*
  - `Fig 3`: Layer 2 Cross-Environment Transfer Scatter (`LIBERO Drop` vs `RoboTwin 2.0 Drop` showing Class I / II / III quadrants + LIBERO False-Positive Rate + `CETI`).
  - `Fig 4`: **Layer 3A–3C Causal Repairability Landscape** (`R_eng` zero-training isolation + `R_ID` vs 3-axis `R_OOD` scatter separating `[Type B]` Data Gaps from `[Type C]` OOD Patch Memorization & `[Type D]` stubborn failures, referenced against Clean-Only SFT controls).
  - `Fig 5`: **Layer 3D White-Box Representation & Attention Attribution** (layer-wise CKA / linear-probe decodability across Vision Encoder → VLM Fusion → Action Head + distractor cross-attention hijacking + paired-architecture internal drift).

### 7.2 Full ICLR 2027 Reviewer Traceability Matrix

| Reviewer & Item | Exact Critique / Question | Frozen `VLA-Diag` Resolution | Verifiable Artifact |
| :--- | :--- | :--- | :--- |
| **`PGxg` W1/Q1 & `yuPs` W1/Q1** | Incremental scientific value over `RoBustVLA` (17 ops, 4 mods) under matched conditions. | Paradigm jump to Cross-Env Causal Diagnosis + 4-Type White-Box Attribution; direct **Matched `RoBustVLA` Slice**; 5 targeted architecture/robust-training controls (`pi0-fast`, `RoVLA`, `MolmoAct2`, `SmolVLA`, `INTACT-zero`). | `Table 1`, `Matched RoBustVLA Slice`, `Fig 2–5` |
| **`PGxg` W2/Q2, `yuPs` W2/Q2, `1GTp` W2/Q3** | `ambiguous_instruction` 92% deletion + unchanged checker confounds unsolvability & robustness. | Rewrite removing 50% truncation hack; **Gate 0.2 VLM Judge + Human audit ($\kappa \ge 0.85$)**; dual-bucket $|G_{\text{valid}}|=1$ vs $|G_{\text{valid}}|>1$ union checker + identifiability rates. | `Table 2`, `artifacts/gate02_identifiability.json` |
| **`PGxg` W3/Q3, `yuPs` W2, `1GTp` Q2** | No zero-strength control; cannot exclude pipeline artifacts. | **Gate 0.1 Zero-Strength Equivalence Gate** ($s=0$) mandatory for both LIBERO & RoboTwin 2.0; forensic resolution of `benchmark_distractor_pool=5` ~25–30 pp bug. | `Table 2`, `artifacts/layer0_gate_report.json`, `Fig A.1` |
| **`PGxg` W2/Q2** | Vulnerability rankings depend on domain weights & uncalibrated severity ranges. | 18 balanced orthogonal ops + equal-weight **5-Domain `Macro-RR`** + `Tail-10%`; **Kendall's $\tau$ Rank-Stability Sensitivity Audit** across 1,000 Dirichlet weights & severity slices. | `artifacts/rank_stability_audit.json` |
| **`PGxg` W3/Q3 & `1GTp` W1/Q2** | Only 5 seeds, no paired CI; shared budget vs native chunks (`AVA-VLA` 8 vs 10); undocumented proprio inputs. | **10 seeds/task**; **Suite-Stratified Task-Clustered Paired Bootstrap 95% CI** ($B=10{,}000$) + Holm-Bonferroni; **Dual-Track** (Native primary + Unified-Horizon control on 7 ops); explicit **12-Model I/O Contract Matrix** + `NC` badges. | `Table 2 (Contracts)`, `artifacts/paired_bootstrap_ci.json` |
| **`1GTp` W1/Q1** | 1,404 legacy hash `9f29e301...` rows; 220 vs 220/280/300/520 step-cap contradiction. | Full clean re-run under **single frozen Manifest v2 SHA-256**; hard-fail resume validation; single-source-of-truth CI table/doc generator; unified suite-matched caps. | `artifacts/layer0_gate_report.json (gate_0_4_provenance)` |
| **`1GTp` W2/Q3** | `missing_proprioception` rule/rate confounding; `distractor_instruction` format/order/length controls & examples; `joint/eef` injection site. | Orthogonal `proprio_dropout_hold` vs `proprio_dropout_zero`; pure obs `proprio_sensor_noise` vs Env `initial_pose_shift`; **Stage 3A 4-way language micro-control** + main-paper example table. | `Table 3 (Lang Examples & 3A Controls)` |

---

## 8. Execution Contracts for Sibling Sessions & Milestone Plan

### 8.1 Contract → `model-experiments` (Layer 0, Layer 1, Layer 2)
- **P0 (Hard Blocker — Layer 0 Fixes & Gates)**:
  1. Fix `benchmark_distractor_pool=5` buried-box bug & `env_wrapper.py` substring bug; fix `paraphrase` entity collision, `ambiguous_instruction` 50% truncation, `distractor_instruction` seeding/punctuation, `proprio_sensor_noise` dead code, `missing_proprioception` atomic split & sticky-zero buffer, `initial_pose_shift` reclassification, and strict manifest SHA resume check.
  2. Build **Manifest v2** (`40 tasks × 18 core ops × 3 severities × 10 seeds` + `s=0` gate manifest + 4 Layer 3C held-out probe specs) and verify **Gate 0.1–0.4** (`artifacts/layer0_gate_report.json`).
  3. Complete **12-Model I/O & Control-Loop Contract Matrix** (`artifacts/model_io_contracts.json`), verifying Gate 0.3 `NC` status on all 4 Proprio-`NC` models (`pi0.5` and `INTACT-zero` `junhanpro @ 6bed47a` [primary `l16d_aug_100k`] verified `nc_verified=True` in `57230f0`; `CogACT-Libero` and `UniVLA` pending Wave 2 live checkpoint confirmation) and logging `pi0_fast_libero` `uses_proprio=True` via `_infer_openpi_proprio_contract()`.
- **P1 (Layer 1 Execution & Statistics)**:
  1. Run Primary Track (`12 models × 18 core ops × 3 sev × 10 seeds`, suite-matched `TASK_MAX_STEPS`, native replan horizon).
  2. Run Unified-Horizon Control Track (`replan_horizon=8` on the 7 control/interface-sensitive ops for differing chunked models).
  3. Replace IID bootstrap in `paired_analysis.py` with **Suite-Stratified Task-Clustered Paired Bootstrap 95% CI** ($B=10{,}000$), Holm-Bonferroni tests, `Macro-RR`, `Tail-10%`, Kendall's $\tau$ rank-stability audit, and the **Matched `RoBustVLA` comparison slice**.
- **P2 (Layer 2 RoboTwin 2.0 Transfer)**:
  1. Factor out the **Simulator-Agnostic Perturbation Middleware** with matched severity scales and run Gate 0.1 (`s=0`) on RoboTwin 2.0.
  2. Evaluate the **Targeted Failure Transfer Matrix** (`6–8` RoboTwin tasks × `10` seeds × `6–8` top Layer 1 failure modes × `5–6` intersection models: `INTACT-zero`, `RoVLA`, `pi0.5`, `pi0-fast`, `OpenVLA-OFT`, `GR00T-N1.7`/`SmolVLA`).
  3. Emit `artifacts/layer2_transfer_matrix.json` with $\rho_{\text{transfer}}$, `CETI`, $r_{\text{curve}}$, $\tau_{\text{Env1}\leftrightarrow\text{Env2}}$, and Class I/II/III verdicts feeding Layer 3.

### 8.2 Contract → `aug-finetune-probe` (Layer 3: Stages 3A–3D)
- **P0 (Immediate — Stage 3A Zero-Training Controls, Parallelizable Now)**:
  1. Implement the **4-way `distractor_instruction` micro-control** (`.?` punctuation-only, length-matched neutral padding + `tokenizer_max_length=48` truncation log, prefix vs suffix, off-topic chatter vs conflicting in-scene goal) — prioritize `OpenVLA-OFT`, `AVA-VLA`, `SmolVLA`, `pi0.5`, `pi0-fast`.
  2. Implement `action_delay` `replan_horizon ∈ {1, 4, 8}` sweep and `proprio_dropout` `hold / zero / small-noise` orthogonal contrast.
  3. Emit `artifacts/layer3a_controls.json` with $R_{\text{eng}}$ and `[Type A]` flags.
- **P1 (Post-Layer 0/2 — Stage 3B & 3C Intervention Probes)**:
  1. Lock a standardized lightweight LoRA fine-tuning recipe + **mandatory Matched-Budget Clean-Only Continued-SFT Control** ($\text{SR}_{\text{ctrl}}$) across target models.
  2. Run Stage 3B (`R_ID`, $\Delta_{\text{clean}}$, $\Delta_{\text{cross}}$) and Stage 3C 3-axis OOD generalization (`S1/S2 → S3`, cross-operator using the **4 dedicated held-out visual probes** `{defocus_blur, compression, splash, camera_shake_dynamic}` + language pairs, and 3-suite → 4th-suite held-out transfer) on Layer-2-verified **Class I** failures.
  3. Classify each `(model, failure)` strictly via Section 6.1 thresholds into `Type B / Type C / Type D / Mixed`.
- **P2 (Stage 3D White-Box Representation & Architecture Attribution)**:
  1. Build unified hook harness for **Vision Encoder / VLM Cross-Modal / Action Head Input** CKA + cosine drift + linear probes + distractor cross-attention hijacking ratio.
  2. Run targeted white-box comparisons on stubborn `Type C/D` failures and key architectural pairs (`pi0.5` vs `pi0-fast`, `GR00T-N1.7` vs `RoVLA`, `UniVLA` blur collapse, `MolmoAct2`, `SmolVLA`, `INTACT-zero`).
  3. Emit `artifacts/layer3_attribution_report.json` matching the 4D Diagnostic Card schema.

### 8.3 Phased Milestone Envelope (Locked Target: NeurIPS 2027 D&B — May 2027)
| Phase | Window | Exit Gate |
| :--- | :--- | :--- |
| **Phase 1 — Hygiene & Gates** | Dec 2026 – Jan 2027 | Layer 0 Gate 0.1–0.4 100% pass; Manifest v2 frozen; all 12 adapters + `INTACT-zero` (`6bed47a`) verified; Stage 3A controls complete. |
| **Phase 2 — Layer 1 & Layer 2** | Jan – Mar 2027 | 12-model LIBERO Core + Dual-Track complete w/ paired CIs; RoboTwin 2.0 Transfer Matrix complete; Class I/II/III split frozen. |
| **Phase 3 — Layer 3 Attribution** | Mar – Apr 2027 | Stage 3B/3C fine-tuning probes (w/ Clean-Only controls) & Stage 3D white-box CKA/attention attribution complete on all Class I cases. |
| **Phase 4 — Paper & Release** | Apr – May 2027 | Auto-generated tables/figures from verified artifacts, `VLA-Diag` paper draft & reproducible open-source release packaged. |
