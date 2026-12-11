# LIBERO-MOR

**A Multimodal Robustness Benchmark Across the Vision-Language-Action Pipeline**

[Benchmark design](#benchmark-design) · [Installation](#installation) · [Quick start](#quick-start) · [Model evaluation](#reproducing-model-evaluation) · [Analysis](#results-and-metrics) · [Custom policies](#adding-a-custom-policy) · [Reproducibility](#reproducibility-checklist-and-interpretation)

For model download links, external simulator assets, checkpoint-version caveats,
and server migration instructions, see [Asset downloads and migration](docs/ASSETS.md).

LIBERO-MOR evaluates VLA policies under 22 deployment-motivated perturbations
across vision, language, proprioception, action execution, and environment
dynamics. It builds deterministic TaskVariants from the 40 original LIBERO
tasks and retains LIBERO's predicate-based success checker.

The frozen protocol contains **13,200 perturbed episodes + 200 paired clean
episodes = 13,400 episodes per model**: 40 tasks × 22 perturbations × 3
severities × 5 seeds. The manifest is an evaluation specification; it does not
contain trajectories or model predictions.

## Benchmark design

LIBERO-MOR evaluates how a VLA policy's task success changes when a
deployment-motivated failure is introduced at a specified interface in the
vision–language–action loop. It is an evaluation framework, not a training
dataset or a new policy model.

```text
Frozen manifest entry
        ↓
Original LIBERO task + deterministic TaskVariant
        ↓
Saved paired initial state
        ↓
Camera / language / state → VLA policy → action → environment
           ↑_________________________________________|
        ↓
Original env.check_success()
        ↓
Episode JSONL → clean–perturbed paired analysis
```

Where possible, perturbations are applied at simulator or task-generation
level: lighting, camera parameters, physical initialization, object dynamics,
and added objects enter the environment/task. Camera-chain failures such as
JPEG compression and blur are applied at the rendered sensor boundary. These
intervention locations are intentionally explicit; the benchmark does not
claim that every condition changes simulator physics.

### Tasks, severities and scale

The frozen protocol contains the 10 original tasks from each of
`libero_spatial`, `libero_object`, `libero_goal`, and `libero_10`. The expanded
LIBERO-Plus task bank and LIBERO-90 are outside this protocol. Task IDs follow
the explicit original-task order recorded in the manifest.

| Component | Count |
| --- | ---: |
| Original tasks | 40 |
| Perturbation types | 22 |
| Severities per perturbation | 3: Easy / Medium / Hard |
| Seed slots per task and condition | 5 |
| Perturbed episodes per perturbation | 600 |
| Perturbed episodes per suite | 3,300 |
| Perturbed episodes per model | 13,200 |
| Unique paired clean episodes per model | 200 |
| Total unique episodes per model | 13,400 |
| Total for seven evaluated models | 93,800 |

Each model's clean baseline has 40 × 5 unique task/seed/initial-state
cells. The clean outcome is reused for the matching perturbation conditions;
it is not treated as 66 independent clean observations.

### Perturbation inventory

The table summarizes the frozen manifest. Exact distributions, application
scopes and runtime behavior are defined in
[`multimodal_manifest.py`](libero/libero/benchmark/multimodal_manifest.py) and
[`multimodal_perturbations.py`](libero/libero/envs/multimodal_perturbations.py).

| Modality | Perturbation ID | Easy / Medium / Hard |
| --- | --- | --- |
| Vision | `gaussian_noise` | Normalized pixel σ: 0.01 / 0.03 / 0.05 |
| Vision | `motion_blur` | Directional kernel: 5 / 9 / 15 px |
| Vision | `defocus_blur` | Gaussian σ: 0.5 / 1.7 / 4.0 px |
| Vision | `compression` | JPEG quality: 90 / 50 / 20 |
| Vision | `brightness` | Light-intensity deviation: 0.10 / 0.40 / 0.75 |
| Vision | `shadow` | Light factors: 0.90 / 0.64 / 0.34; ambient and direction also vary |
| Vision | `splash` | Target image coverage: 0.05 / 0.17 / 0.36 |
| Vision | `occlusion` | Target image coverage: 0.10 / 0.20 / 0.40 |
| Vision | `camera_shake` | Translation σ: 0.002 / 0.008 / 0.024 m; rotation bounds: 0.7 / 2.8 / 8.4° |
| Vision | `camera_pose_shift` | Translation bounds: 0.01 / 0.03 / 0.05 m; rotation bounds: 5 / 10 / 15° |
| Language | `paraphrase` | Synonym probability: 0.20 / 0.50 / 0.85 |
| Language | `ambiguous_instruction` | Nominal attribute/relation removal: 0.25 / 0.60 / 0.92 |
| Language | `distractor_instruction` | Additional clauses: 1 / 2 / 3 |
| Language | `typo` | Character corruption probability: 0.03 / 0.10 / 0.24 |
| Proprioception | `joint_state_noise` | Nominal joint-position σ: 0.01 / 0.03 / 0.05 rad |
| Proprioception | `eef_pose_noise` | Nominal position σ: 0.01 / 0.03 / 0.05 m; rotation: 5 / 10 / 15° |
| Proprioception | `missing_proprioception` | Drop probability: 0.10/hold, 0.50/zero, 1.00/zero |
| Action | `action_execution_noise` | Normalized action σ: 0.01 / 0.05 / 0.10 |
| Action | `action_delay` | Delay: 1 / 3 / 5 control steps |
| Action | `action_dropout` | Zero-action probability: 0.05 / 0.10 / 0.20 |
| Environment | `object_dynamics` | Mass/friction ranges: [0.80,1.25] / [0.67,1.50] / [0.50,2.00] |
| Environment | `distractor_object` | Added objects: 1 / 3 / 5 |

Vision contributes 6,000, language 2,400, proprioception 1,800, action
1,800, and environment 1,200 perturbed episodes. Thus an overall mean across
all 22 perturbations weights perturbation types equally, not modalities equally.

Important implementation qualifications:

- Joint/EEF noise in this version modifies physical `qpos`/`qvel` at episode
  initialization. It is not observation-only sensor noise. EEF parameters are
  converted to joint disturbances, so nominal units do not guarantee a fixed
  realized Cartesian displacement after settling.
- `camera_shake` is declared as an episode-static camera-parameter intervention
  in the frozen manifest; do not interpret its label alone as a measured
  temporal camera-vibration spectrum.
- `occlusion` and `splash` use sensor-boundary masks, not physical obstacles.
- Language transforms are heuristic. Ambiguous instructions can make the
  original target underspecified while the checker still tests the original
  goal; the removal probability alone does not describe the complete text
  transformation.
- Missing-proprioception severity changes both drop probability and replacement
  convention, so it is not a probability-only dose curve.

## What is included

- Deterministic benchmark generation and the frozen `benchmark_manifest.json`.
- TaskVariant perturbations, original BDDL tasks and saved initial states.
- Headless MuJoCo execution, clean pairing, sharding, resume and diagnostics.
- Unified `reset()` / `predict(observation, language_instruction, robot_state)`
  policy contract, model adapters and isolated model workers.
- Paired success-rate, degradation and robustness analysis with CSV/JSON/plots.
- Contract, reproducibility, action-convention and analysis tests.

Large scene assets, model weights, raw rollout results and server-specific
experiment launchers are installed or generated separately. This repository
does not train models or start a full benchmark on installation.

This is a core-code release. It does not bundle model weights, seven-model
result JSONL files, multi-GB scene assets, or private experiment histories.
The frozen manifest can be reproduced exactly; reproducing a numerical model
score additionally requires the matching checkpoint, upstream model runtime,
normalization statistics, and complete execution configuration. An available
adapter does not make an arbitrary checkpoint a validated LIBERO baseline.

## Installation

Use Python 3.10 and a dedicated environment. Clone this repository instead of
keeping multiple editable LIBERO installations in the same environment.

```bash
git clone https://github.com/Cqhddyb/LIBERO-MOR.git
cd LIBERO-MOR
python3.10 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[analysis,test]'
```

A Python 3.10 Conda environment is also suitable. Use Linux with an NVIDIA
driver for accelerated simulation and model inference. Manifest generation,
dry-run planning, and analysis are CPU-only. GPU memory requirements depend on
the selected checkpoint and precision.

Manifest generation and analysis need no simulator or model checkpoint.
For rollouts, install a PyTorch build appropriate for your GPU, followed by
`python -m pip install -r requirements-sim.txt`. Model dependencies belong in
their upstream environments; see [model integration](docs/models.md).

The reference simulator stack pins robosuite 1.4.1 and MuJoCo 3.4.0 in
[`requirements-sim.txt`](requirements-sim.txt). Install a PyTorch build suitable
for your driver before installing these requirements:

```bash
# Install PyTorch using the instructions appropriate for your CUDA/driver.
python -m pip install -r requirements-sim.txt
```

Do not assume the simulator environment can also satisfy every model's
Torch/JAX/Transformers requirements. Use separate upstream environments and
the isolated-worker/server adapters where necessary. No model weights are
downloaded as part of the core installation.

Download `assets.zip` from the
[LIBERO-Plus asset repository](https://huggingface.co/datasets/Sylvest/LIBERO-plus/tree/main).
Extract it under `libero/libero/` so it creates `assets/`, or reuse an existing
asset directory:

```bash
export LIBERO_CONFIG_PATH="$PWD/.cache/libero"
export MPLCONFIGDIR="$PWD/.cache/matplotlib"
export TMPDIR="$PWD/.tmp"
mkdir -p "$TMPDIR"
python scripts/configure_libero.py --assets /path/to/LIBERO-plus/assets --check-assets
```

If assets were extracted in place, omit `--assets`. The configuration command
is also usable without assets for data-only tests; omit `--check-assets`.
See [installation details](docs/installation.md).

For CPU-only generation/tests, configure paths without checking scene assets:

```bash
export LIBERO_CONFIG_PATH="$PWD/.cache/libero"
export MPLCONFIGDIR="$PWD/.cache/matplotlib"
export TMPDIR="$PWD/.tmp"
mkdir -p "$TMPDIR"
python scripts/configure_libero.py
```

Use this configuration block in each new shell. The helper refuses to replace
an existing different configuration or asset location. Keep only one editable
package providing the `libero` namespace in each environment. The included
40 BDDL files and 40 initial-state files are sufficient task data for evaluation;
demonstration datasets are not required. Only load trusted checkpoints and
initial-state files, since the upstream formats use Python/PyTorch serialization.

## Quick start

Run all commands below from the repository root. The first two checks require
neither a simulator nor a model checkpoint.

### 1. Verify and regenerate the specification

```bash
python scripts/verify_release.py
```

Rebuild the manifest and verify repeatability without running a model:

```bash
python scripts/generate_benchmark_manifest.py \
  --config configs/benchmark/full.yaml \
  --output outputs/benchmark_manifest.json --verify-reproducibility
sha256sum benchmark_manifest.json outputs/benchmark_manifest.json
```

Both SHA256 values must equal
`2b1caa800b6fd9fd6420fad15b0eef1a000919dd365327b8313ac53ba4ef2d89`.
Generation writes metadata only: it does not instantiate MuJoCo, run a policy,
or overwrite the frozen manifest when using the output path shown above.

### 2. Inspect an evaluation plan

Inspect a bounded evaluation plan without loading MuJoCo or weights:

```bash
python scripts/evaluate_vla.py --policy mock --condition paired \
  --max-episodes 5 --dry-run
```

The default balanced selection chooses five perturbed variants, one from each
modality. For the frozen manifest these share one clean cell, so the printed
plan contains five perturbed rollouts plus one clean rollout. `--dry-run`
prints a plan to stdout; it does not create an episode-result JSONL or load
weights. Inspect the reported counts instead of assuming the episode cap is
the total number of rollouts.

### 3. Validate headless simulation with a mock policy

After installing the simulator and assets, run a short integration check:

```bash
CUDA_VISIBLE_DEVICES=0 python scripts/run_headless.py --backend auto --gpu 0 \
  --python "$(command -v python)" -- \
  scripts/evaluate_vla.py --policy mock --condition paired \
  --max-episodes 5 --max-steps 10 --fail-fast-infrastructure \
  --output results/mock_smoke.jsonl
```

The mock policy returns zero actions. Its success rate is **not** a model
baseline; this check validates loading, perturbation application and result
serialization only. Real-model examples are in [docs/models.md](docs/models.md).
Expected: six `execution_valid: true` episode records, checker calls, and no
infrastructure errors. Success is not expected from this no-op policy.

No physical display is needed. The launcher preflights EGL and can fall back
to Xvfb/GLFW if Xvfb is installed. OSMesa is an explicit alternative when its
system libraries are available; the launcher does not install those libraries.
`--gpu` selects the physical EGL device. It does not itself restrict CUDA
visibility: set `CUDA_VISIBLE_DEVICES` explicitly for policy inference. With
one visible CUDA GPU, use `device: cuda:0` in model kwargs, even when the
physical GPU has a different index.

### 4. Validate result analysis

Analyze the integration output (this does not produce model baseline scores):

```bash
python scripts/analyze_paired_results.py \
  --clean-results results/mock_smoke.jsonl \
  --perturbed-results results/mock_smoke.jsonl \
  --output-dir outputs/mock_analysis
```

Run the tests after configuring project-local LIBERO paths:

```bash
python -m pytest -q
```

The release check recorded 57 passing tests and 5 passing subtests, covering
manifest reproducibility, execution contracts, model/action interfaces,
calibration selection, and paired analysis. See [validation](docs/validation.md)
for the distinction between source checks, real simulator smoke, and model
evaluation. No model benchmark is launched by these tests.

## Reproducing model evaluation

### Supported adapters and evaluated model families

The seven model families used in the evaluation are listed below in a fixed
order. Their weights and upstream inference stacks are supplied separately.

| Model | Evaluator policy / factory | Required model-specific preparation |
| --- | --- | --- |
| OpenVLA-OFT | `--policy openvla_oft` | OFT source, LIBERO checkpoint, suite normalization statistics |
| π0.5 | `--policy pi05` | OpenPI runtime, compatible LIBERO checkpoint, `pi05_libero` config |
| UniVLA | `--policy univla` | UniVLA source, matching suite checkpoint and `action_decoder.pt` |
| GR00T-N1.7 | `--policy groot_n1` | GR00T LIBERO server, matching suite checkpoint and vision backbone |
| AVA-VLA | `--policy external`, `benchmark_plugins.factories:ava_policy` | AVA model environment and its required Transformers implementation |
| TBD-VLA | `--policy external`, `benchmark_plugins.factories:tbd_policy` | Saved policy/processors, matching LeRobot runtime and backbone assets |
| CogACT | `--policy cogact` | Compatible CogACT checkpoint/runtime; Dexbotic format is detected separately |

Development adapters for OpenVLA, π0 and Octo are also included. Their
availability is not a claim that they were included in the seven-model
evaluation or that a base checkpoint solves LIBERO. The generic registry has
eight native family entries; AVA/TBD are integrated through external factories,
so registry membership is not the paper's model list.

See [model integration](docs/models.md) for source-path variables, isolated
interpreters, normalization keys and the GR00T server. A static preflight can
be run without loading weights:

```bash
python scripts/model_registry.py --report outputs/model_compatibility.json
python scripts/evaluate_multimodel.py --output-dir outputs/model_plan
```

The second command writes a bounded plan, not rollouts. Do not add `--execute`
until the selected policies have working runtimes and checkpoints. Use the
single-policy evaluator for explicit suite/checkpoint jobs.

### Start with a real-policy clean smoke

Example for OpenVLA-OFT; replace the two `/path/to/...` locations with your
own local assets, and run this in an environment with OFT inference support:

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

Here `gaussian_noise/easy` selects representative manifest rows only: because
the condition is `clean`, no Gaussian perturbation is applied. The fixed
filters select five distinct task cells rather than five perturbations of the
same cell. The suite is passed to OFT to resolve its action-normalization key.
Confirm that the checkpoint contains the corresponding suite statistics.

`--max-steps 0` uses the normal suite-specific policy-step budget:

| Suite | Policy steps | Default settling steps |
| --- | ---: | ---: |
| `libero_spatial` | 220 | 10 |
| `libero_object` | 280 | 10 |
| `libero_goal` | 300 | 10 |
| `libero_10` | 520 | 10 |

The environment control rate is 20 Hz. The horizon above is not the model's
prediction-chunk length or its replanning interval. For example, OFT's
`num_open_loop_steps` and OpenPI's `replan_steps` govern how many predicted
actions are executed before the next model inference. There is no universal
10-step replanning setting across models.

Repeat the clean check for every suite/checkpoint to be evaluated. Some clean
failures can be legitimate; persistent zero success, invalid actions,
unexpected arm motion or wrong gripper behavior require a pipeline diagnosis,
not immediate promotion to a full run. Do not select tasks based on smoke
success to improve the eventual reported score.

For a π0.5 paired smoke, use its matching OpenPI environment/checkpoint:

```bash
CUDA_VISIBLE_DEVICES=0 python scripts/run_headless.py --backend auto --gpu 0 -- \
  scripts/evaluate_vla.py --policy pi05 --policy-name pi0.5 \
  --checkpoint /path/to/pi05-libero-checkpoint \
  --policy-kwargs '{"repo_path":"/path/to/openpi","config_name":"pi05_libero","device":"cuda:0","replan_steps":5}' \
  --suites libero_spatial --condition paired --max-episodes 5 \
  --max-steps 0 --fail-fast-infrastructure \
  --output results/pi05_paired_smoke.jsonl
```

These examples demonstrate the interface; they do not pin every dependency
or establish equivalence to all historical paper runs. Record actual input
resolution, checkpoint identity and execution settings for your experiment.

### Run a deterministic calibration subset

Generate a subset from the frozen manifest without changing that manifest:

```bash
python scripts/generate_calibration_subset.py \
  --manifest benchmark_manifest.json \
  --output outputs/calibration_subset.json
```

Defaults are 4 suites × 3 tasks (IDs 0,4,9) × 9 perturbations × 3 severities
× 3 seed slots: 972 perturbed plus 36 unique clean episodes per model. The
subset records variant IDs and its source manifest hash. Inspect a plan first:

```bash
python scripts/evaluate_vla.py --policy mock \
  --subset-spec outputs/calibration_subset.json \
  --condition paired --allow-large-run --dry-run
```

For a suite-specific OFT job after successful clean validation:

```bash
CUDA_VISIBLE_DEVICES=0 python scripts/run_headless.py --backend auto --gpu 0 -- \
  scripts/evaluate_vla.py --policy openvla_oft --policy-name OpenVLA-OFT \
  --checkpoint "$MOR_OFT_CHECKPOINT" \
  --policy-kwargs '{"device":"cuda:0","num_open_loop_steps":8}' \
  --subset-spec outputs/calibration_subset.json --suites libero_spatial \
  --condition paired --allow-large-run --max-steps 0 --resume \
  --fail-fast-infrastructure --output results/oft_calibration_spatial.jsonl
```

### Full paired benchmark

Only proceed after clean and calibration checks. The command below is an
explicit large evaluation, not an installation or quick-start step. OFT must
run one suite per invocation so normalization is unambiguous:

```bash
for MOR_SUITE in libero_spatial libero_object libero_goal libero_10; do
  CUDA_VISIBLE_DEVICES=0 python scripts/run_headless.py --backend auto --gpu 0 -- \
    scripts/evaluate_vla.py \
    --manifest benchmark_manifest.json \
    --policy openvla_oft --policy-name OpenVLA-OFT \
    --checkpoint "$MOR_OFT_CHECKPOINT" \
    --policy-kwargs '{"device":"cuda:0","num_open_loop_steps":8}' \
    --suites "$MOR_SUITE" --condition paired \
    --max-episodes 3300 --allow-large-run --max-steps 0 \
    --camera-height 128 --camera-width 128 \
    --resume --fail-fast-infrastructure \
    --output "results/oft_full/$MOR_SUITE.jsonl" || break
done
```

Each complete suite file has 3,300 perturbed and 50 clean execution units.
Across four suites this is 13,200 perturbed plus 200 clean. For models with
suite-specific checkpoints, select the matching checkpoint for each suite
rather than pointing every job to an arbitrary shared directory.

The evaluator caps small runs at 32 planned rollouts unless
`--allow-large-run` is supplied. `--max-episodes` bounds selected perturbed
manifest rows, not the number of unique clean rows or the combined rollout
count. Without `--resume`, an existing output file is rewritten; use a new
output location for every distinct model/checkpoint/protocol. Resume validates
manifest and policy identity but is not a substitute for comparing all
checkpoint, runtime and CLI settings yourself.

For multiple GPUs, use the same selection arguments and distinct
`--num-shards N --shard-index I` values, with one output file per shard and
explicit CUDA visibility/EGL device selection. Clean cells and perturbed IDs
are partitioned separately, so a shard may not contain every clean partner
needed for its own perturbed rows: merge the complete shard set before paired
analysis. Keep `N`, filters and policy name unchanged when resuming. The CLI
does not reserve GPUs or manage other users' jobs; schedule only on available
resources.

## Results and metrics

### Episode result format

The evaluator writes one JSON object per executed episode. Core fields are:

| Field | Meaning |
| --- | --- |
| `variant_id` | Perturbed variant identifier, or a clean representative ID |
| `policy_name` | Stable identity used for pairing and reporting |
| `condition` | `clean` or `perturbed` |
| `success` | Boolean from the original LIBERO checker |
| `episode_length` | Executed policy steps, excluding settling |
| `runtime` | Episode execution time in seconds |
| `pairing_key` | Suite, task ID, seed slot and saved initial-state ID |
| `perturbation` | Perturbation/severity metadata; null for clean |
| `manifest_sha256` | Source specification identity |
| `execution_valid`, `error` | Infrastructure/execution validity |
| `success_checker`, `success_checker_called` | Original-checker audit information |

Additional fields include active TaskVariant metadata, policy seed protocol
and model metadata. Preserve the original JSONL records for auditing. A
simulator/dependency failure is not a valid unsuccessful rollout. Conversely,
a recognized policy-prediction failure under a valid execution remains a model
failure in the denominator; do not remove it to increase success rate.

### Analyze a completed evaluation

For one mixed clean/perturbed file, pass the same path twice:

```bash
python scripts/analyze_paired_results.py \
  --clean-results results/model.jsonl \
  --perturbed-results results/model.jsonl \
  --output-dir outputs/model_analysis
```

Separate clean and perturbed files are also supported. To combine the four
completed OFT suite files from the example above:

```bash
mkdir -p outputs
awk 'NF' \
  results/oft_full/libero_spatial.jsonl \
  results/oft_full/libero_object.jsonl \
  results/oft_full/libero_goal.jsonl \
  results/oft_full/libero_10.jsonl > outputs/oft_full.jsonl

python scripts/analyze_paired_results.py \
  --clean-results outputs/oft_full.jsonl \
  --perturbed-results outputs/oft_full.jsonl \
  --output-dir outputs/oft_full_analysis
```

Concatenation only combines files; it does not certify completeness or remove
duplicates. Before reporting a full score, verify 13,200 unique perturbed
variant IDs, 200 unique clean keys, matching manifest/checkpoint/protocol,
and no invalid rows. For legacy or independently launched files, reconcile
duplicate clean keys and reject conflicting outcomes. The analyzer rejects
duplicate perturbed records and missing/unmatched clean pairs.

Outputs include:

| Output | Contents |
| --- | --- |
| `overall.csv` | Clean/perturbed SR, paired degradation and relative robustness |
| `by_modality.csv` | Five-domain breakdown |
| `by_severity.csv` | Easy/Medium/Hard aggregation |
| `by_suite.csv` | Four-suite breakdown |
| `by_perturbation.csv` | All individual perturbation results |
| `severity_curves.csv` | Per-model, per-perturbation, per-severity results |
| `severity_monotonicity.csv` | Point-estimate ordering and trend diagnostics |
| `perturbation_effectiveness.csv` | Observed success-drop diagnostics |
| `paired_episodes.csv` | Episode-level paired outcomes |
| `summary.json` | Metrics, definitions, coverage and diagnostics |
| `*.pdf`, `*.png` | Overall, breakdown, severity, radar and ranking plots |

Use `--no-plots` to produce tables and JSON only. The core analysis CLI exports
PDF and PNG; custom paper-figure compositions are not part of this release.

### Metric definitions

- **SR_clean**: success rate of the matched clean population.
- **SR_perturbed**: success rate of the evaluated perturbed episodes.
- **ΔSR = SR_perturbed − SR_clean**: negative values indicate degradation.
- **Absolute drop = SR_clean − SR_perturbed**: positive values indicate degradation.
- **RR = SR_perturbed / SR_clean**: undefined when clean SR is zero.

CSV/JSON success rates and RR are fractions; plots show SR as percentages.
When `SR_clean = 0`, RR remains `null`, not zero. RR can exceed one; do not
clip it. Grouped clean rates reuse the corresponding clean outcome for each
paired condition. On a complete balanced evaluation, the overall matched
clean rate equals the 200-cell clean baseline; on a subset its weighting can
differ from an unweighted average of all available clean rows.

The main robustness score concerns 13,200 perturbed episodes. If reporting a
combined 13,400-episode SR, count each of the 200 clean executions once:

```text
SR_combined = (unique clean successes + perturbed successes) / 13,400
```

Do not average SR_clean and SR_perturbed with equal weights to obtain that
combined rate. Do not inflate the clean sample size by reusing its paired
outcome. The core analyzer provides Wilson SR intervals and a paired
episode-level bootstrap for ΔSR; these are not task-clustered confidence
intervals. Publication-level inference across dependent conditions requires
an explicitly chosen task-clustered procedure and multiplicity treatment.

## Adding a custom policy

Implement the interface in
[`vla_policy.py`](libero/libero/benchmark/vla_policy.py):

```python
from libero.libero.benchmark.vla_policy import VLAPolicy

class MyPolicy(VLAPolicy):
    name = "my-policy"

    def reset(self):
        # Clear temporal history and any queued action chunk.
        raise NotImplementedError

    def predict(self, observation, language_instruction, robot_state):
        # Preprocess the supplied inputs and return a finite (7,) float32 action.
        raise NotImplementedError
```

This is an implementation template, not an executable baseline. Expose a
factory, for example `my_package:make_policy`, that accepts `checkpoint_path`
plus your configured keyword arguments and returns the implemented policy:

```bash
CUDA_VISIBLE_DEVICES=0 python scripts/run_headless.py --backend auto --gpu 0 -- \
  scripts/evaluate_vla.py \
  --policy external --policy-name my-policy \
  --policy-target my_package:make_policy \
  --checkpoint /path/to/my-checkpoint \
  --policy-kwargs '{"device":"cuda:0"}' \
  --suites libero_spatial --condition paired --max-episodes 5 \
  --output results/my_policy_smoke.jsonl
```

No manifest, environment or success-checker changes are needed. The action is
a 7-D LIBERO command: normalized delta position, normalized delta orientation,
and gripper (`-1` open, `+1` close). Shape validation alone does not convert an
upstream action space. Apply the checkpoint's normalization, coordinate and
gripper conversions in the adapter, not by editing the benchmark.

Policies must use the supplied policy-visible images, instruction and state.
Do not retrieve pristine inputs or hidden simulator state to bypass a
perturbation. If a model does not consume proprioception, disclose that fact;
little change under missing state is not evidence of superior state robustness.
For conflicting dependencies, use the provided isolated-worker pattern. Keep
GR00T servers on localhost unless you deliberately configure network security.

## Reproducibility checklist and interpretation

Three different reproduction goals should not be conflated:

1. **Specification reproduction:** regenerate the manifest and verify the
   published SHA256. This is CPU-only and byte-exact.
2. **Execution reproduction:** validate task loading, paired states, actual
   perturbation application, action interface and original checker. Mock
   simulation can test this, but cannot establish VLA performance.
3. **Model-score reproduction:** use the exact checkpoint and inference stack,
   successful clean checks, normal horizons, and a complete audited result set.
   Merely selecting the same model-family name is insufficient.

For every reported run, save:

- Repository commit, frozen manifest hash, command line and selected variants.
- Checkpoint source/revision and file hashes; normalization and processor files.
- Upstream model commits, dependency versions, CUDA/driver and numerical precision.
- Raw render resolution, model resize/crop, cameras and image orientation.
- Actual state fields, prompt template, tokenizer, truncation and context limits.
- Environment control frequency, settling, episode horizon, predicted chunk and
  actual executed steps before replanning.
- Policy/environment RNG handling, worker reset behavior, shard layout and resume history.
- Original JSONL records, infrastructure failures and any replacement-run mapping.

The evaluator records pairing/seed metadata and seeds supported runtimes. This
does not guarantee bitwise reproducibility across all GPU kernels or upstream
frameworks. For a new stochastic adapter, verify that model initialization and
first-call lazy loading do not consume a different random stream in the first
clean episode. Confirm clean-vs-clean repeatability before attributing a small
paired difference to a perturbation. Do not treat success at nominal zero
strength as proof of an identity transform without testing that path.

The existing implementation and frozen parameters are preserved for
reproducibility, not silently retuned to make severity curves monotonic.
Nominal severity, realized intervention magnitude and policy success are
different quantities. Pixel-defined blur also depends on raw render resolution;
identical kernel sizes at 128 and 256 pixels are not equal field-of-view damage.
Language underspecification, state-input availability and the mixed missing-state
replacement rules must be considered when interpreting domain-level scores.
Use separately versioned specifications/results for revised operators or
controlled ablations instead of relabeling historical outcomes.

## Repository structure

```text
LIBERO-MOR/
├── benchmark_manifest.json          # Frozen 13,200-variant specification
├── benchmark_config.yaml            # Deterministic generation configuration
├── configs/                         # Benchmark sizes and model registry
├── libero/libero/
│   ├── benchmark/                   # Generator, policy contract, adapters, metrics
│   ├── envs/                        # Simulator/task/sensor/actuator interventions
│   ├── bddl_files/                  # 40 original task definitions
│   ├── init_files/                  # 40 saved initial-state files
│   └── assets/                      # External scene assets, not tracked
├── benchmark_plugins/               # Isolated AVA/TBD/Octo workers
├── scripts/                         # Generation, evaluation, analysis and setup
├── tests/                           # CPU contracts and reproducibility tests
├── docs/                            # Installation, models, protocol and validation
└── release_checksums.json            # Public source snapshot integrity inventory
```

Generated `results/`, `outputs/`, checkpoints and local caches are excluded
from version control. Keep new results separate from frozen inputs.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| LIBERO prompts for paths or imports the wrong task bank | Export a project-local `LIBERO_CONFIG_PATH`, run the setup helper, and check for competing editable LIBERO installs. |
| XML, mesh or texture file not found | Verify the complete LIBERO-Plus scene assets and the package-relative asset link with `--check-assets`. |
| EGL initialization fails on a remote server | Expose NVIDIA graphics/EGL devices, check the physical device index, or use Xvfb/OSMesa with the required host libraries. A monitor is not needed. |
| CUDA model loads on an unintended GPU | Set `CUDA_VISIBLE_DEVICES`; `--gpu` selects EGL, not the CUDA-visible set. |
| Model import, backbone or tokenizer failure | Prepare the matching upstream environment and all checkpoint assets; isolated factories default to offline loading. |
| Clean SR is unexpectedly zero | Check the exact LIBERO checkpoint, action statistics, action/gripper conventions, cameras, image orientation and normal episode horizon before increasing scale. |
| OFT rejects suite selection or normalization key | Evaluate one suite per invocation and use that checkpoint's matching suite statistics. |
| Paired analysis reports missing partners | Merge every shard of the same selection, verify clean keys and policy names, and reject mixed checkpoint/protocol files. |
| RR is null | The matched clean SR is zero; investigate the baseline rather than replacing the ratio. |
| Source-integrity verification fails after an edit | Preserve the original snapshot; intentional source/documentation changes need a new checksum inventory. |

## Protocol and code map

See [protocol](docs/protocol.md) for severity semantics, paired denominators,
episode horizons and sharding. Perturbation parameters are defined in
`libero/libero/benchmark/multimodal_manifest.py`; execution is implemented in
`libero/libero/envs/multimodal_perturbations.py` and
`scripts/execute_benchmark.py`. The policy evaluator is
`scripts/evaluate_vla.py`; metrics live in
`libero/libero/benchmark/paired_analysis.py`.

## Acknowledgements and provenance

This implementation builds on
[LIBERO](https://github.com/Lifelong-Robot-Learning/LIBERO) and
[LIBERO-Plus](https://github.com/sylvestf/LIBERO-plus). Scene/task perturbations
are applied at simulator or task level where applicable. Camera-chain failure
modes such as compression, blur and lens occlusion operate at the render
boundary; they are part of the evaluated sensor interface.

See [third-party notices](THIRD_PARTY_NOTICES.md) and
[release provenance](docs/release_provenance.md). The snapshot's test and
simulation checks are recorded in [release validation](docs/validation.md).
Upstream code and assets
retain their respective terms; this release does not assign a new blanket
license to third-party material.
