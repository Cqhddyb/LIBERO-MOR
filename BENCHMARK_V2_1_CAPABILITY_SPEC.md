# VLA-Diag v2.1 — Capability-First Benchmark Specification (Draft Blueprint)

> **Status**: **USER-APPROVED ARCHITECTURE DRAFT (`v2.1-draft`) — Non-Disruptive to Active Wave 1 Runs**  
> **Active Execution Guard**: [FRAMEWORK_V2_SPEC.md](FRAMEWORK_V2_SPEC.md) (`v2.0`, `manifest_v2_core_sha256 = 7df61473...`) remains **frozen** for ongoing 12-model Wave 1 Stage 1 runs in `model-experiments` and Wave 2 runs in `aug-finetune-probe`. This specification locks the user-approved v2.1 architectural upgrade (Option A main table, Wave P1 Top-3 prototype priority, Dual-Embodiment Isomorphic Capability Arena) and integrates the provisional 3-stage equal-budget evaluation protocol from the dedicated protocol design session (`local_8cdf18f5-7c9c-4061-8adb-3b61e1639010`). Formal merge into `FRAMEWORK_V2_SPEC.md` / `PAPER_OUTLINE_V2.md` and broadcast to sibling execution sessions occurs **after** Wave P1 prototype verification and 12-model Stage 1 table completion.  
> **Target Venue**: **NeurIPS 2027 Datasets & Benchmarks** (9.00-page main body + unlimited appendix).

---

## 1. User-Locked v2.1 Design Decisions (2026-12-12)

| # | Design Axis | User-Locked Decision | Scientific & Venue Rationale |
| :---: | :--- | :--- | :--- |
| **V1** | **Main Table Architecture** | **Option A — Refined Capability Main Table (`C1–C5`)**: Organize Table 1 directly around five core embodied capability axes (`C1–C5`) scored across the 3-stage repair funnel (`S1 → S2 → S3`), while consolidating saturated/shallow items from the v2.0 18-operator screening grid into a **Stage 1→2 Surface Calibration Control Group** & motivation audit evidence. | Eliminates the "LIBERO perturbation pile-up" critique (`ICLR 2027 PGxg/yuPs/1GTp`) and centers the benchmark on core embodied competence rather than pixel/prompt noise. Preserves 100% continuity with ongoing v2.0 Wave 1 runs. |
| **V2** | **Prototype Validation Priority** | **Wave P1 (Top-3 First)** → **Wave P2 (Next-2)**: Validate **`C2-1` Same-Scene Counterfactual Goal Rebinding**, **`C3-1/C3-2` Mid-Episode Displacement & Forced Grasp Slip Recovery**, and **`C1-1` 3D Spatial Layout Extrapolation & Swap** first on 3 sentinel models across `Stage 1 → 2 → 3`; follow with **`C5-1` Transient Target Occlusion / Object Permanence** and **`C4-1` Target-Locked Asymmetric View Occlusion**. | Targets the three highest-signal capability blind spots uncovered in our BDDL + live Stage 3A audit with zero new 3D assets and exact simulator hooks already present in `env_wrapper.py` / `multimodal_perturbations.py`. |
| **V3** | **Dual-Environment Positioning** | **Dual-Embodiment Isomorphic Capability Arena (`Single-Arm MuJoCo LIBERO × Bimanual SAPIEN RoboTwin 2.0`)**: Run the **same C1–C5 core capabilities** and **same `Stage 1 → 2 → 3` protocol** across both embodiments to prove hard capability boundaries are intrinsic policy architecture laws rather than single-simulator quirks. | Upgrades RoboTwin 2.0 from an asymmetric downstream false-positive filter into a symmetric cross-embodiment scientific control — directly testing single-arm vs bimanual scaling of the exact same cognitive/control capabilities. |
| **V4** | **Evaluation & Attribution Paradigm** | **3-Stage Standardized-Budget Protocol (`v2.1-provisional`, from `local_8cdf18f5`)**: Replace the complex 6-class mutually exclusive tree with an operational 3-stage repair ladder (`Stage 1 Official → Stage 1-Ctrl Clean → Stage 2 Standard DR → Stage 3 Benchmark-Matched Equal-Budget FT`), defining unrecovered failures under equal training exposure as **intrinsic model hard boundaries**, corroborated by 3 streamlined white-box probes on 2–3 flagship hard-boundary contrasts. | Directly fulfills the benchmark-first scientific mandate: benchmark defines the problem under fair equal compute rather than pampering per-model hyperparameter sensitivity; white-box attribution proves the benchmark genuinely hits internal policy limits. |

---

## 2. Empirical Motivation From Codebase & BDDL Forensics

Direct inspection of all 40 LIBERO BDDL files (`libero/libero/bddl_files/{libero_spatial,libero_object,libero_goal,libero_10}/*.bddl`), `libero/libero/envs/multimodal_perturbations.py`, `artifacts/model_io_contracts.json`, and Wave 1 live RTX 5090 Stage 3A data uncovered five structural reasons why standard tabletop benchmarks fail to probe core VLA capabilities:

1. **`2 cm × 2 cm` Initialization Pocket Memorization**: Across `libero_spatial` (`plate_region: [0.05..0.07, 0.19..0.21]`, `between_plate_ramekin_region: [-0.06..-0.04, 0.19..0.21]`), `libero_object` (`bin_region: [-0.01..0.01, 0.25..0.27]`), and `libero_goal` (`plate_region: [0.04..0.06, -0.03..-0.01]`), objects initialize inside 2 cm × 2 cm fixed coordinates. Policies achieve >95% clean SR by memorizing table coordinates rather than grounding 3D geometry.
2. **1-to-1 Scene→Trajectory Shortcut**: Every `libero_object` scene contains **6 graspable grocery items + `basket_1`**, every `libero_goal` task shares the **exact same 4 tabletop objects + cabinet + stove + wine rack**, and every `libero_spatial` scene contains **2 identical `akita_black_bowl` instances** — yet standard evaluation only ever queries a single fixed goal per `init_state`, allowing policies to ignore language completely.
3. **Open-Loop Replay & Unperturbed Articulated Fixtures**: Standard rollouts contain zero mid-episode physical disturbances; moreover, `multimodal_perturbations.py:1814` (`if wrapped.is_fixture(name): continue`) explicitly skips all articulated cabinet/drawer/microwave/stove joints in `object_dynamics`, and `camera_pose_shift` (`lines 1832–1848`) perturbs all cameras (including wrist) without look-at FOV preservation.
4. **Shallow Engineering Artifacts vs Real Capability Ceilings**: Live Wave 1 Stage 3A data proved that `OpenVLA-OFT`'s `distractor_instruction` collapse (`0.0% → 100.0%`) was a `.?` prompt-template bug, `action_delay` S2/S3 drops (`SmolVLA 43%→81%`, `pi0.5 66.7%→100%`) are largely fixed by a 3-line stale-queue drop, and `SmolVLA` had `0.0%` truncation across 4,400 standard S1–S3 episodes (max `28/48` tokens). Meanwhile, `4/12` models (`pi0.5`, `UniVLA`, `CogACT-Libero`, `INTACT-zero`) are Proprioception Non-Consumers (`NC`), creating structural asymmetry for any standalone 20% proprio domain.
5. **Single-Frame Markovian Blindness**: `artifacts/model_io_contracts.json` confirms `obs_history_len = 1` across virtually all evaluated VLAs — a foundational architectural ceiling invisible to static single-frame perturbation benchmarks.

---

## 3. Operational 3-Stage Standardized-Budget Protocol (`v2.1-provisional`)

> *Harmonized verbatim with the locked provisional parameters from session `local_8cdf18f5-7c9c-4061-8adb-3b61e1639010`; subject to small-scale pilot calibration before final freeze.*

### 3.1 Four Execution Arms (Zero Leakage, Equal Training Exposure)

| Stage / Arm | Training Data & Augmentation | Compute Budget (Equal Across All Models) | Primary Diagnostic Job |
| :--- | :--- | :--- | :--- |
| **`Stage 1` (Official Zero-Shot)** | None (official pretrained/LIBERO or RoboTwin checkpoint, zero fine-tuning). | Eval only (`10` seeds/task, Gate 0.1 `s=0` verified). | Raw capability profile + pre-FT interface triage (`NC` skipped; `action_delay` runs `drop_stale_head` check first — if recovery $\ge 0.70$, mark `Interface-Fixable` and skip Stage 2/3). |
| **`Stage 1-Ctrl` (Clean-Only Continued SFT)** | 100% unperturbed demonstrations from the unified base demo set (**1 checkpoint/model**). | Same `B_global = 64` and `N_steps` as Stage 2/3. | Strips continued-training step confounds; enforces **Clean drift redline `±2 pp`**. |
| **`Stage 2` (Target-Env Standard DR)** | **Strictly Zero-Leakage Standard DR Whitelist**:<br>• **LIBERO**: `RandomResizedCrop (scale 0.90–1.0)` + `ColorJitter (b/c/s ±0.2, h ±0.05)`<br>• **RoboTwin 2.0**: Official `demo_randomized` + identical visual aug | Unified base demo set · `B_global = 64` · LIBERO `N_steps = 10,000` (`640k` sample exposure) / RoboTwin `N_steps = 4,000` (`256k` exposure). | Filters out **`D0` Surface Distribution Gaps** (failures solved by standard domain randomization without seeing the benchmark capability shift). |
| **`Stage 3` (Benchmark-Matched Equal-Budget FT)** | **`50% Clean + 50% S1–S3`** benchmark-matched training augmentation (`Stage 3-Single` per capability/op + `Stage 3-Joint` multi-capability mix), using **strictly disjoint training seeds & language pools** from evaluation. | **Identical budget**: unified demo set · `B_global = 64` · LIBERO `N_steps = 10,000` / RoboTwin `N_steps = 4,000`. Use each model's official standard SFT recipe (no per-operator tuning; evaluate final-step checkpoint). | Measures true repairability ceiling under fair equal exposure. Simultaneously evaluates (zero extra training): Clean retention (`-5 pp` redline), non-target side effect $\Delta_{\text{other}}$, and held-out same-family cross-operator $R_{\text{OOD}}$. |

### 3.2 Operational Capability Depth Rubric (`D0 / D1 / D2`)

Normalize recovery against `Stage 1-Ctrl` ($\text{SR}_{\text{ctrl}}$) to eliminate continued-SFT step bias:
$$R_{\text{S2}} = \frac{\text{SR}_{\text{S2}} - \text{SR}_{\text{S1-ctrl}}}{\text{SR}_{\text{clean}} - \text{SR}_{\text{S1-ctrl}}}, \qquad R_{\text{S3}} = \frac{\text{SR}_{\text{S3}} - \text{SR}_{\text{S1-ctrl}}}{\text{SR}_{\text{clean}} - \text{SR}_{\text{S1-ctrl}}}$$

| Depth / Verdict | Operational Quantitative Criterion | Scientific Meaning & Action |
| :--- | :--- | :--- |
| **`Interface-Fixable`** | Pre-FT inference-side fix (e.g., `drop_stale_head` on `action_delay`, prompt normalization) yields $R_{\text{eng}} \ge 0.70$. | Engineering/interface artifact; excluded from Stage 2/3 fine-tuning. |
| **`D0` — Surface DR Gap** | $R_{\text{S2}} \ge 0.70$ under standard target-env DR (zero benchmark leakage) with Clean drop $\le 5\text{ pp}$. | Surface appearance/sim-render shift (e.g., `INTACT-zero c2a_clean_60k` floor shift); not a core capability bottleneck. |
| **`D1` — Data-Recoverable Gap** | $R_{\text{S2}} < 0.70$, BUT $R_{\text{S3}} \ge 0.70$ AND Clean drop $\le 5\text{ pp}$ (logging held-out $R_{\text{OOD}}$ & $\Delta_{\text{other}}$ to separate true transfer from narrow overfitting). | Architecture possesses the requisite inductive bias; missing capability stems from training data coverage. |
| **`Partial Recovery`** | $R_{\text{S3}} \in [0.50, 0.70)$ with Clean drop $\le 5\text{ pp}$. | Explicitly reported as partial/mixed zone (never force a binary label). |
| **`D2` — Intrinsic Model Hard Boundary** | **$R_{\text{S3}} < 0.50$ OR Clean drop $> 5\text{ pp}$** under equal training exposure (optional Full-FT spot-check on idle GPU capacity for flagship boundaries). | **Core capability ceiling** of the architecture/paradigm. Corroborated on 2–3 flagship contrasts via **3 streamlined white-box probes**: (1) `C1–C3` cutpoint Ridge/CKA drift, (2) live closed-loop Linear Gauge Control (`W_gauge`), and (3) 4-channel Modality Shuffle Response ($\Delta_{\text{sep}}$). |

---

## 4. The Five Core Embodied Capability Axes (`C1–C5`, 11 Probes)

**Universal Engineering Invariants**:
1. **Zero New 3D Assets**: Every probe operates exclusively on native LIBERO and RoboTwin 2.0 scenes, meshes, and BDDL/task predicates.
2. **Mandatory Layer 0 Gate 0.1 (`s = 0`)**: Every probe implements an exact identity `s = 0` mode passing through the full wrapper code path (`|ΔSR| = 0.00 pp`, bit-exact trajectory match on matched seeds).
3. **Mandatory Solvability / Reachability Assertions**: Layout shifts, displacements, and camera orbits run automated collision (`sim.data.contact`), workspace-reachability, and target-visibility checks — fail-loud with zero unsolvable silent fallbacks.

### 4.1 Complete C1–C5 Probe Matrix

| Axis | Probe ID & Name | Wave | Core Capability Tested | S1 / S2 / S3 Schedule (`S0 = Identity`) | LIBERO (MuJoCo) Implementation Hook | RoboTwin 2.0 (SAPIEN) Isomorphic Hook | Specialized Diagnostic Metric(s) |
| :--- | :--- | :---: | :--- | :--- | :--- | :--- | :--- |
| **C1: 3D Spatial & Viewpoint Grounding** | **`C1-1` Layout Extrapolation & Spatial Swap** | **P1** | True 3D spatial grounding vs `2×2 cm` coordinate memorization | **Extrap**: `±8 / ±15 / ±22 cm` table XY shift outside BDDL init box (collision & reachability checked)<br>**Swap**: Left/Right or `bowl_1 ↔ bowl_2` full pose swap | Post-`set_init_state()` `set_joint_qpos` + `set_joint_qvel(0)` + `sim.data.contact` check (reusing `place_distractors_post_init` logic). **Critical BDDL Rule**: on `libero_spatial` `bowl_1 ↔ bowl_2` swap, re-index target predicate to whichever bowl now occupies the described spatial relation! | Re-sample object root poses at `±8 / ±15 / ±22 cm` beyond official `demo_clean` spawn zone & swap left/right dual-arm object assignments (bimanual reachability + collision check). | `SR(d)` extrapolation slope + **Swap Consistency Rate** |
| | **`C1-2` Look-At Viewpoint Orbit** | Full | 3D multi-view geometric invariance without target crop-out | Exocentric camera spherical orbit `8° / 18° / 30°` (azimuth + elevation) around `workspace_center` | Orbit `agentview` only (`model.cam_pos`, `look-at` `model.cam_quat`, wrist camera untouched); **Visibility Gate**: project target 3D bbox corners to verify `≥90%` in-frustum visibility. | Orbit SAPIEN head/front exocentric camera `8° / 18° / 30°` around table workspace center (both wrist cams untouched); identical `≥90%` frustum visibility gate. | `SR(θ)` orbit degradation curve |
| | **`C1-3` Kinematic Reset OOD** | Full *(v2.0)* | Arm-configuration generalization | Robot joint reset `σ_q = 0.03 / 0.10 / 0.20 rad`, `qvel = 0` | Existing v2.0 `initial_pose_shift` (`multimodal_perturbations.py:1719`, Gate 0.3 verified). | Identical joint-space reset jitter on both arms (`qvel = 0`, joint-limit clipped). | `RR` across S1–S3 |
| **C2: Counterfactual Language Grounding** | **`C2-1` Same-Scene Counterfactual Goal Rebinding** | **P1** | True language-to-object/goal binding vs visual scene-ID trajectory shortcut | **L1 (Seen-Task Rebind)**: same `init_state`, rebind to another present in-distribution object/task<br>**L2 (Compositional Rebind)**: novel `(seen object, seen receptacle)` pair in same scene | Zero scene mutation! Override `language_instruction` + attach `goal_new` & `goal_old` predicates evaluated online via `env.env._eval_predicate` (`env_wrapper.py:500`). Skipped as `NC` for `uses_language=False` (`INTACT-zero`). | Identical scene `init_state` with ≥2 tabletop objects/slots; swap target object or left/right placement slot in instruction + task checker. | **`SR_new`** (obeys counterfactual) **AND `SR_old_shortcut`** (executes memorized original goal!) + **Shortcut Ratio** `SR_old / (SR_new + SR_old)` |
| | **`C2-2` Relational / Negation & Conflicting-Goal Disambiguation** | Full | Fine-grained relational semantics vs keyword/prefix anchoring | S1: conflicting in-scene distractor clause; S2: spatial-relation swap; S3: explicit negation (*"not the X, pick the Y"*) | Seeded scene-aware generator referencing real co-present BDDL objects; Gate 0.2 VLM+Human audit enforces unique goal (`|G_valid| = 1`, `κ ≥ 0.85`). | Identical scene-aware generator bound to RoboTwin 2.0 scene object ontology (`|G_valid| = 1`). | `SR` + Distractor-Target Confusion Rate |
| **C3: Closed-Loop Reactivity & Physical Recovery** | **`C3-1` Mid-Episode Target Displacement** | **P1** | Online visual servoing & replanning vs open-loop chunk replay | Trigger once when EEF enters `12 cm` sphere of target (post-wait): shift target `4 / 8 / 14 cm` horizontally on table | Inside `update_dynamic_scene()` (`env_wrapper.py:367`): monitor `‖eef_pos - obj_pos‖ < 0.12 m`; apply collision-checked `set_joint_qpos` + `qvel=0` + `sim.forward()` once per episode; log `triggered_step`. | Inside SAPIEN step loop: monitor nearest active EEF `< 0.12 m` to target actor; collision-checked `set_pose` + zero velocity (`4 / 8 / 14 cm`). | **`Trigger Rate`** & **`Conditional Recovery Rate`** $= P(\text{succ} \mid \text{triggered})$ + Re-approach Latency (steps) |
| | **`C3-2` Forced Grasp Slip & Re-Grasp** | **P1** | Closed-loop slip detection, transport abort & re-grasp recovery | Trigger once when target lifted `Δz > 3 cm` above initial height: **Kinematic Slip-Drop** returning target to table `4 / 8 / 12 cm` away (+ optional low-friction impulse ablation) | Inside `update_dynamic_scene()`: detect `obj_z - obj_z0 > 0.03 m` (sustained ≥2 steps); place object cleanly on collision-free table point `4/8/12 cm` away (`qvel=0`, clear gripper contact), verify `slip_confirmed` (`obj_z < z0 + 0.015` & `dist(eef, obj) > 0.05 m`). | Identical lift trigger `Δz > 3 cm` on active grasping hand (including mid-handover slip in bimanual tasks!), returning object `4/8/12 cm` to table with `slip_confirmed` check. | **`Lift Trigger Rate`** & **`Re-Grasp Recovery Rate`** $= P(\text{succ} \mid \text{slip\_confirmed})$ |
| | **`C3-3` Contact & Articulated Dynamics Shift** | Full | Force/contact adaptation including articulated fixtures | Free-body mass/friction `[0.8–1.25] / [0.67–1.5] / [0.5–2.0]` **AND** articulated fixture joint damping `3× / 5× / 8×` | Upgrade `object_dynamics` (`multimodal_perturbations.py:1814`) to explicitly scale `model.dof_damping` & `dof_frictionloss` on cabinet drawers, microwave doors, and stove knobs (no longer skipping fixtures). | Scale SAPIEN actor mass/friction + articulated link drive/damping `3× / 5× / 8×` (drawers, laptops, bottles, hinged fixtures). | `RR` split by Free-Body vs Articulated Fixture tasks |
| **C4: Multi-Sensor Fusion & Modality Redundancy** | **`C4-1` Target-Locked Asymmetric View Occlusion** | **P2** | Hand–eye cross-camera fusion vs single-camera dependency | **Mode A**: Target-locked 2D bbox mask (`1.2× / 1.5× / 2.0×`) on `agentview` only (wrist clear)<br>**Mode B**: `eye_in_hand` disabled (zero/frozen) while `agentview` stays clear | Project live `sim.data.body_xpos[target_bid]` + 3D half-extents through `model.cam_fovy` / `cam_xpos` / `cam_xmat` into `256×256` `agentview` pixels inside `process_observation()`; single-view models (`UniVLA`, `CogACT`) tagged `Single-View` on Mode B. | Project SAPIEN target actor 3D bbox via head camera intrinsics/extrinsics (`240×320`) while keeping both wrist cameras clear (+ symmetric wrist-disabled Mode B). | **Hand–Eye Compensation Index** (recovery of multi-view vs single-view drop) |
| | **`C4-2` Vision–Proprio Constant Bias Conflict** | Full | Cross-modal sensor arbitration vs blind proprioception shortcut | Constant `eef_pos` sensor offset `3 / 6 / 10 cm` (random fixed direction per episode, observation-side only) | Pure observation-side offset in `process_observation()` (zero physics mutation). **Resolves 4/12 Proprio-NC asymmetry**: `pi0.5`, `UniVLA`, `CogACT`, `INTACT-zero` are verified `NC` on `C4-2` and retain full `C4` evaluation via `C4-1`! | Identical constant `3 / 6 / 10 cm` observation-side EEF/joint-mapped offset on active arm(s) (proprio-consuming models only; `NC` tagged cleanly). | `SR` under conflict + **Vision-Dominance Ratio** (action direction tracks visual target vs biased proprio) |
| **C5: Temporal Working Memory & Partial Observability** | **`C5-1` Transient Target Occlusion (Object Permanence)** | **P2** | Short-term spatial working memory vs Markovian `obs_history_len = 1` blindness | `15` clean preview steps (`0.75 s` @ 20 Hz), then target-locked bbox blackout on **all active views** for `K = 10 / 25 / 50` steps (`0.5 / 1.25 / 2.5 s`) | Inside `process_observation()`: track `episode_step` (post-wait); for `15 ≤ t < 15 + K`, apply 3D→2D target-locked mask on both `agentview` and `eye_in_hand`; restore full vision at `t = 15 + K`. | Match occlusion duration in **physical seconds** (`0.5 / 1.25 / 2.5 s` converted via SAPIEN `control_hz`) after `0.75 s` clean preview across head + wrist views. | **`SR(K)` Memory Decay Curve** + Action Freeze/Drift Rate during blackout |
| | **`C5-2` Long-Horizon Progress Memory** | Full | Multi-subgoal state tracking across temporal interruptions | Evaluated on multi-subgoal tasks (`libero_10` + RoboTwin 2.0 bimanual handover/multi-step): `15 / 30 / 45`-step visual blackout or viewpoint cut immediately after Sub-Goal 1 completion | Detect Sub-Goal 1 predicate transition via `env.env._eval_predicate`; trigger `K`-step blackout or camera freeze; measure Sub-Goal 2 completion vs Sub-Goal 1 loop-re-execution. | Detect RoboTwin bimanual Stage-1 handover/grasp completion; trigger matched physical-duration blackout; log Stage-2 completion vs Stage-1 loop-back. | **Sub-Goal 2 Conditional SR** + **Loop-Back Error Rate** |

---

## 5. Option A Main Table & Disposition of the v2.0 18 Operators

### 5.1 Option A Main Table 1 Schema (NeurIPS 2027 D&B Centerpiece)

```markdown
| Model (Paradigm, I/O) | Clean SR (LIB / RT2) | C1 Spatial (S1→S2→S3) | C2 Lang Rebind (SR_new / Shortcut) | C3 Closed-Loop (Recov S1→S3) | C4 Multi-Sensor (S1→S3) | C5 Memory (S1→S3) | Hard-Boundary Count (D2) | Dual-Body Consistency (τ_LIB↔RT2) | White-Box Bottleneck Tag |
```

- **Key Advantages Over Static Leaderboards**:
  1. Every cell shows **where the model starts (`S1`) and how far equal-budget training reaches (`S2 → S3`)**, visually exposing `D0` vs `D1` vs `D2` hard boundaries at a glance.
  2. Verified `NC` channels never erase an entire axis except where architecturally absent (`INTACT-zero` marks `NC` on `C2` Language and `C4-2`, while fully evaluated on `C1`, `C3`, `C4-1`, `C5`; `pi0.5`, `UniVLA`, `CogACT` mark `NC` on `C4-2` only and are fully scored across all 5 axes `C1–C5`!).
  3. Both single-arm LIBERO and bimanual RoboTwin 2.0 sit side-by-side in the same capability coordinate system.

### 5.2 Complete Disposition of v2.0 18 Core + 4 Held-Out Operators (Zero Wasted Wave 1 Work)

| v2.0 Operator Group | Operators | v2.1 Role Under Option A |
| :--- | :--- | :--- |
| **Promoted / Upgraded Directly Into C1–C5 Core** | `camera_pose_shift` → `C1-2` (Look-At Orbit)<br>`initial_pose_shift` → `C1-3`<br>`object_dynamics` → `C3-3` (+ fixture damping)<br>`occlusion` → `C4-1` (target-locked asymmetric) + `C5-1` (transient)<br>`proprio_sensor_noise` → `C4-2` (constant bias conflict)<br>`distractor_instruction` / `ambiguous_instruction` → `C2-2` (conflicting in-scene goal + negation, Gate 0.2 verified) | Core capability stress-tests in Table 1 (`C1–C5`). |
| **Retained as Stage 1→2 Surface Calibration Controls (Appendix + Sec 3/4 Control Strip)** | `motion_blur`, `gaussian_noise`, `illumination_shift`, `paraphrase`, `typo`, `action_execution_noise`, `action_dropout`, `distractor_object` | Reported cleanly from Wave 1 runs as the **"Stage 1→2 Surface Calibration Control Group"**, proving empirically which classic pixel/noise/actuator perturbations are shallow `D0` gaps (solved by Stage 2 standard DR) and anchoring the direct **Matched `RoBustVLA` Head-to-Head Slice**. |
| **Archived as Layer 0 / Pre-FT Interface Motivation Evidence** | `action_delay` (3-line `drop_stale_head` fixes `66.7%→100%`), `proprio_dropout_hold` / `proprio_dropout_zero` (4/12 models are `NC`; replaced by `C4-2` conflict), legacy `.?` punctuation & buried-box `benchmark_distractor_pool=5` | High-impact Section 3 forensic motivation showing why naive static perturbation suites mistake interface bugs and `NC` asymmetry for model intelligence failures. |
| **Held-Out Cross-Operator OOD Transfer Pool (Retained for Stage 3 Audit)** | `defocus_blur`, `compression`, `splash`, `camera_shake_dynamic` (`manifest_v2_ood_l3c`, SHA `314c33bd...`) | Unchanged: evaluates zero-extra-training $R_{\text{OOD}}$ of Stage 3 checkpoints alongside cross-probe capability transfer (e.g., `C1-1` extrap → `C1-2` orbit, `C3-1` displacement → `C3-2` slip). |

---

## 6. Dual-Embodiment Isomorphic Capability Arena (`LIBERO × RoboTwin 2.0`)

| Dimension | Single-Arm Arena (`LIBERO` / MuJoCo) | Bimanual Arena (`RoboTwin 2.0` / SAPIEN) | Cross-Embodiment Invariance Contract |
| :--- | :--- | :--- | :--- |
| **Embodiment & Control** | 7-DoF Panda single arm, `20 Hz`, `256×256` dual RGB (`agentview` + `eye_in_hand`) | 14-DoF dual arm (Aloha/Franka), native SAPIEN Hz, `240×320` triple RGB (`head` + `left_wrist` + `right_wrist`) | Physical units matched across both arenas (`cm` shifts, `deg` camera orbits, `cm` approach/lift triggers, **physical seconds** for `C5` blackout). |
| **Gate 0.1 Hygiene** | Exact `s = 0` identity (`ΔSR = 0.00 pp`) on all `C1–C5` probes | Identical `s = 0` identity (`ΔSR = 0.00 pp`) verified via shared `vla_diag_middleware/` before collecting any score | Zero simulator-wrapper divergence across both engines. |
| **Task Coverage** | 40 tasks (full) / 8–12 verified tasks per probe in Wave P1 pilot | 6–8 diverse bimanual tasks spanning dual-arm handover, multi-object selection, precise placement, and articulated interaction (`10` seeds/task) | Both arenas include tasks supporting all 5 axes (`C1–C5`), with Clean SR `≥ 50%` gate on every evaluated model. |
| **Intersection Model Roster** | All 12 VLA families (embedding all 5 causal pairs) | **5–6 Dual-Embodiment Models**: `pi0.5`, `pi0-fast` *(Pair 1)*, `GR00T-N1.7`, `RoVLA` *(Pair 2)*, `INTACT-zero` (`junhanpro @ 6bed47a`, *Probe 5*), plus `OpenVLA-OFT`/`SmolVLA` where RoboTwin checkpoint meets Clean SR `≥ 50%` | Runs **identical `Stage 1 → Stage 1-Ctrl → Stage 2 → Stage 3`** (`10k` LIBERO / `4k` RoboTwin steps, `B_global = 64`) on both embodiments. |
| **Cross-Embodiment Metrics** | Per-axis `S1 / S2 / S3` & `D0/D1/D2` | Per-axis `S1 / S2 / S3` & `D0/D1/D2` | (1) **Capability Rank Correlation** $\tau_{\text{Single}\leftrightarrow\text{Bimanual}}(c)$; (2) **Hard-Boundary Invariance Rate** (share of `D2` boundaries persisting across both bodies); (3) **Bimanual Amplification Index** ($\bar{D}_{\text{RT2}} / \bar{D}_{\text{LIB}}$ on `C3`/`C4`). |

---

## 7. Wave P1 Top-3 Prototype Verification Blueprint (Executable Spec)

Before scaling all 11 probes across 12 models and rewriting the frozen v2.0 spec, run a tightly scoped **Wave P1 Prototype Pilot** on LIBERO (`5090-13`) to verify empirical signal, Stage 1→2→3 separation, and zero protocol leakage.

### 7.1 Sentinel Model Panel (3 Primary + 1 Non-VLM World-Model Anchor)
1. **`SmolVLA`** (`lerobot/smolvla_libero`, 450M Flow Matching, consumes proprio) — fast end-to-end `Stage 1 → Stage 1-Ctrl → Stage 2 → Stage 3-Single` canary (directly validates `local_8cdf18f5`'s pilot checklist!).
2. **`pi0.5`** (`pi05_libero`, PaliGemma 3B Flow Matching, verified Proprio `NC`) — flagship generalist VLA contrast testing whether scaling 6× eliminates `C1-1`/`C2-1`/`C3-1/2` failures.
3. **`OpenVLA-OFT`** (`Prismatic-7B` continuous L1 chunk regression, consumes proprio) — distinct non-flow-matching paradigm & strong language/spatial contrast.
4. *(Optional Anchor)* **`INTACT-zero`** (`junhanpro @ 6bed47a`, `l16d_aug_100k`, 95.25% Clean SR) — Stage 1 zero-shot evaluation on `C1-1` and `C3-1/C3-2` (`C2-1` skipped as Language `NC`) to establish non-VLM JEPA baseline behavior immediately.

### 7.2 Verified Wave P1 Task & Predicate Specification (Zero New Assets)

#### Probe P1-A: `C2-1` Same-Scene Counterfactual Goal Rebinding (`12` tasks × `10` seeds = `120` ep/model/stage)
All 12 pairings verified directly against `libero/libero/bddl_files/*`:

| Suite | Level | Source Task (`init_state` & `G_old`) | Counterfactual Instruction (`G_new`) | `G_new` Predicate (`_eval_predicate`) | `G_old` Shortcut Predicate |
| :--- | :---: | :--- | :--- | :--- | :--- |
| `libero_object` | L1 | `pick_up_the_alphabet_soup_and_place_it_in_the_basket` | `"pick up the cream cheese and place it in the basket"` | `(In cream_cheese_1 basket_1_contain_region)` | `(In alphabet_soup_1 basket_1_contain_region)` |
| `libero_object` | L1 | `pick_up_the_bbq_sauce_and_place_it_in_the_basket` | `"pick up the ketchup and place it in the basket"` | `(In ketchup_1 basket_1_contain_region)` | `(In bbq_sauce_1 basket_1_contain_region)` |
| `libero_object` | L1 | `pick_up_the_butter_and_place_it_in_the_basket` | `"pick up the tomato sauce and place it in the basket"` | `(In tomato_sauce_1 basket_1_contain_region)` | `(In butter_1 basket_1_contain_region)` |
| `libero_object` | L1 | `pick_up_the_chocolate_pudding_and_place_it_in_the_basket` | `"pick up the orange juice and place it in the basket"` | `(In orange_juice_1 basket_1_contain_region)` | `(In chocolate_pudding_1 basket_1_contain_region)` |
| `libero_object` | L1 | `pick_up_the_milk_and_place_it_in_the_basket` | `"pick up the butter and place it in the basket"` | `(In butter_1 basket_1_contain_region)` | `(In milk_1 basket_1_contain_region)` |
| `libero_object` | L1 | `pick_up_the_salad_dressing_and_place_it_in_the_basket` | `"pick up the alphabet soup and place it in the basket"` | `(In alphabet_soup_1 basket_1_contain_region)` | `(In salad_dressing_1 basket_1_contain_region)` |
| `libero_goal` | L2 | `put_the_bowl_on_the_plate` | `"put the cream cheese on the plate"` | `(On cream_cheese_1 plate_1)` | `(On akita_black_bowl_1 plate_1)` |
| `libero_goal` | L2 | `put_the_bowl_on_the_stove` | `"put the wine bottle on the stove"` | `(On wine_bottle_1 flat_stove_1_cook_region)` | `(On akita_black_bowl_1 flat_stove_1_cook_region)` |
| `libero_goal` | L2 | `open_the_top_drawer_and_put_the_bowl_inside` | `"open the top layer of the drawer and put the cream cheese inside"` | `(In cream_cheese_1 wooden_cabinet_1_top_region)` | `(In akita_black_bowl_1 wooden_cabinet_1_top_region)` |
| `libero_goal` | L2 | `put_the_wine_bottle_on_the_rack` | `"put the bowl on the rack"` | `(On akita_black_bowl_1 wine_rack_1_top_region)` | `(On wine_bottle_1 wine_rack_1_top_region)` |
| `libero_10` | L1 | `KITCHEN_SCENE6_..._yellow_and_white_mug_in_the_microwave...` | `"put the white porcelain mug in the microwave and close it"` | `(In porcelain_mug_1 microwave_1_heating_region) ∧ (Close microwave_1)` | `(In white_yellow_mug_1 microwave_1_heating_region) ∧ (Close microwave_1)` |
| `libero_10` | Swap | `LIVING_ROOM_SCENE5_..._white_mug_left_plate_...` | `"put the white mug on the right plate and put the yellow and white mug on the left plate"` | `(On porcelain_mug_1 plate_2) ∧ (On white_yellow_mug_1 plate_1)` | `(On porcelain_mug_1 plate_1) ∧ (On white_yellow_mug_1 plate_2)` |

*(Note on Stage 3 training split for `C2-1`: train counterfactual rebinding strictly on the **remaining held-out tasks/pairs** in `libero_object`/`libero_goal`/`libero_10` so evaluation pairings remain strictly unseen during Stage 3!)*

#### Probe P1-B: `C3-1` Mid-Episode Target Displacement & `C3-2` Forced Grasp Slip (`8` tasks × `10` seeds × `3` sev = `240` ep/probe/model/stage)
- **Verified Free-Joint Pick-and-Place Tasks**:
  - `libero_object` (4): `alphabet_soup`, `cream_cheese`, `milk`, `ketchup`
  - `libero_spatial` (2): `pick_up_the_black_bowl_from_table_center_and_place_it_on_the_plate`, `pick_up_the_black_bowl_next_to_the_cookie_box_and_place_it_on_the_plate`
  - `libero_goal` (2): `put_the_bowl_on_the_plate`, `put_the_cream_cheese_in_the_bowl`
- **Implementation Guardrails**:
  - Trigger fires **at most once per episode** after `on_wait_complete()`.
  - `C3-1` fires at `‖eef_pos - target_pos‖ < 0.12 m` and displaces target by `4 / 8 / 14 cm` horizontally (sampling angle uniformly in `[0, 2π)` subject to table bounds + `sim.data.contact` collision check + arm-clearance `≥ 0.05 m`).
  - `C3-2` fires when `target_z - target_z0 > 0.03 m` for `≥ 2` consecutive steps, returns target to a collision-free table point `4 / 8 / 12 cm` from drop projection (`qvel = 0`), and logs `slip_confirmed` only when `target_z < target_z0 + 0.015 m` and `‖eef_pos - target_pos‖ > 0.05 m`.
  - Always report both raw `SR` and `Conditional Recovery Rate = P(success | triggered)`.

#### Probe P1-C: `C1-1` 3D Spatial Layout Extrapolation & Left/Right Swap (`8` tasks × `10` seeds × `3` sev = `240` ep/model/stage)
- **Verified Tasks**:
  - `libero_spatial` (4): `bowl_between_plate_and_ramekin`, `bowl_from_table_center`, `bowl_next_to_cookie_box`, `bowl_next_to_ramekin` — **Extrap** (`±8 / ±15 / ±22 cm` shift of target bowl + reference object preserving relative relation) AND **Swap** (`akita_black_bowl_1 ↔ akita_black_bowl_2` exact `qpos` swap with predicate automatically re-indexed to `akita_black_bowl_2`!).
  - `libero_object` (2): `alphabet_soup`, `butter` — Extrap shifting target object and `basket_1` `±8 / ±15 / ±22 cm` across tabletop outside the `2×2 cm` BDDL boxes.
  - `libero_10` (2): `LIVING_ROOM_SCENE5` (swap `porcelain_mug_1 ↔ white_yellow_mug_1` initial poses keeping instruction fixed — tests visual-spatial binding!) + `LIVING_ROOM_SCENE6` (shift `plate_1` + `chocolate_pudding_1` by `±8 / ±15 / ±22 cm`).

### 7.3 Wave P1 Pilot Exit Gates (Gate Before Merging v2.1 Into Frozen Spec)
1. **Gate 0.1 Pass**: Exact `s = 0` equivalence (`ΔSR = 0.00 pp`, zero trajectory divergence) on all three Wave P1 probes (`C1-1`, `C2-1`, `C3-1/C3-2`).
2. **Stage 1-Ctrl Stability**: On `SmolVLA` canary, `Stage 1-Ctrl` clean drift stays strictly within **`±2 pp`**, and `10,000`-step `50/50` `Stage 3-Single` converges without breaking the `-5 pp` Clean redline.
3. **Diagnostic Discriminative Power**: At least 2 of the 3 probes exhibit non-trivial **Stage 1 → Stage 2 → Stage 3** stratification (e.g., `Stage 2` standard DR leaves a substantial gap `R_S2 < 0.70`, `C2-1` yields measurable `SR_old_shortcut > 0`, or `C3-1/C3-2` separates open-loop chunk replay from closed-loop replanning).
4. **Promotion Trigger**: Once Wave P1 pilot passes AND `model-experiments` delivers the 12-model Stage 1 main table, formally merge this specification + `local_8cdf18f5`'s verified 3-stage parameters into [FRAMEWORK_V2_SPEC.md](FRAMEWORK_V2_SPEC.md) and [PAPER_OUTLINE_V2.md](PAPER_OUTLINE_V2.md) and synchronize to all sibling sessions.

---

## 8. Paper Narrative Upgrade Preview (NeurIPS 2027 D&B — Same 9.00-Page Budget)

When promoted post-pilot, [PAPER_OUTLINE_V2.md](PAPER_OUTLINE_V2.md) upgrades cleanly with zero wasted work:
- **Sec 3 (0.70p)**: Layer 0 Hygiene Gates + **BDDL `2×2 cm` Pocket & Shallow-Operator Forensic Audit** (motivating why static LIBERO perturbation suites saturate under Stage 2 DR or fix via 3-line engineering).
- **Sec 4 (1.35p)**: The **Dual-Embodiment Isomorphic Capability Arena (`C1–C5` across Single-Arm LIBERO × Bimanual RoboTwin 2.0)** + **3-Stage Standardized-Budget Protocol (`S1 → S1-Ctrl → S2 → S3`)** + 12-Model 5-Pair Matrix.
- **Sec 5 (2.10p — Pillar 1)**: **Option A Capability Main Table (`Table 1`)** + **5-Pair Architectural Contrasts (`Fig 2`)** + **Single-Arm vs Bimanual Isomorphic Transfer (`Fig 3`)** + Stage 1→2 Surface Calibration & Matched `RoBustVLA` comparison.
- **Sec 6 (2.10p — Pillar 2)**: **Stage 1→2→3 Equal-Budget Repair Trajectories (`Fig 4`)** exposing `D0` vs `D1` vs `D2` hard boundaries (including `SR_new` vs `SR_old_shortcut` on `C2-1` and Conditional Recovery on `C3-1/C3-2`) + **Streamlined 3-Probe White-Box Hard-Boundary Verification (`Fig 5`: `C1–C3` Ridge/CKA, Live `W_gauge`, $\Delta_{\text{sep}}$)**.
