# Frozen evaluation protocol

## Coverage

Four original LIBERO suites each contribute 10 tasks: `libero_spatial`,
`libero_object`, `libero_goal`, and `libero_10`. MOR task IDs 0–9 follow the
manifest's explicit original-task order. The expanded LIBERO-Plus task bank
and LIBERO-90 are outside this protocol.

| Modality | Perturbations | Perturbed episodes |
| --- | --- | ---: |
| Vision | Gaussian noise, motion blur, defocus blur, compression, brightness, shadow, splash, occlusion, camera shake, camera pose shift | 6,000 |
| Language | Paraphrase, ambiguous instruction, distractor instruction, typo | 2,400 |
| Proprioception | Joint-state noise, end-effector pose noise, missing proprioception | 1,800 |
| Action | Execution noise, delay, dropout | 1,800 |
| Environment | Object dynamics, distractor objects | 1,200 |

Each perturbation has 600 episodes: 40 tasks × 3 severities × 5 seed slots.
Each severity has 4,400 perturbed episodes. Clean evaluation has 200 unique
task/seed/init-state cells, shared across all perturbations and severities.

The published manifest is copied byte for byte from the experiment protocol.
Its parameter tables, seeds and initial-state assignments are unchanged.
`easy`, `medium` and `hard` are the three frozen MOR severities; inherited
five-level schedule helpers are not the full benchmark protocol.

## TaskVariant execution

Manifest entry → original task → deterministic TaskVariant → reset to paired
saved state → policy rollout → original `env.check_success()` → JSONL result.

Scene, task, state, sensor and actuator changes enter at their corresponding
interfaces. In particular, initial-state noise, per-observation missing state,
static camera changes and per-control-step action faults have different scopes;
see `APPLICATION_SCOPES` and `SEVERITY_PARAMETERS` in `multimodal_manifest.py`.
The original success predicates remain unchanged. A non-monotone success curve
alone is not evidence that a physical magnitude is incorrectly implemented.

Use `--max-steps 0` for the suite-specific policy horizons: spatial 220,
object 280, goal 300, LIBERO-10 520 steps. The default settling period is 10
steps. A smoke override such as `--max-steps 10` must not be used for reporting
model performance. Rendering defaults to 128 × 128; adapters perform their
own model-specific resizing, state packing and action conversion. Pass the
same environment settings to every model and record all overrides.

## Pairing, resume and scale

Pairing key: `(suite, task_id, seed_index, init_state_id)` plus policy identity.
The evaluator seeds each paired cell deterministically and resets policy state
for each episode. A clean environment is created separately from a perturbed
one. Clean results can be reused across the 66 conditions for that paired cell.

Start with a bounded, successful clean real-policy smoke before a full run.
The CLI bounds runs by default; use `--max-episodes 13200 --allow-large-run
--condition paired` explicitly for the full protocol. `--num-shards N
--shard-index I` partitions the selection; `--resume` keeps valid existing
results and fills missing/invalid rows. Clean rows can occur in multiple shard
files: verify/deduplicate by policy and clean pairing key before combining
files, and reject conflicting duplicate outcomes. Never sum raw line counts as
if every line were a unique clean cell.

## Result schema and analysis

Required result fields include `variant_id`, `policy_name`, `success`,
`episode_length`, and `runtime` (seconds). The evaluator additionally records
condition, suite/task/seed/init-state pairing, perturbation/severity,
execution validity, checker metadata and model provenance. Runtime and rollout
failure are distinct from infrastructure or checkpoint-loading errors.

`analyze_paired_results.py` writes an overall table, modality/severity/suite and
individual-perturbation tables, paired degradation/relative-robustness tables,
a JSON summary, and PDF/PNG plots. It accepts separate clean/perturbed inputs
or one mixed file passed to both flags. Strict pairing/duplicate checks prevent
silently accepting incompatible pairs; examine input-quality diagnostics.

Success rates are fractions in CSV/JSON and percentages in plots. In the
analysis code **ΔSR = SR_perturbed − SR_clean** (negative means degradation),
with `absolute_drop = SR_clean − SR_perturbed`,
and **RR = SR_perturbed / SR_clean**. RR is undefined if clean SR is zero;
do not replace that case with zero. Grouped clean rates are evaluated on the
matching perturbed pairing population, so grouped/overall paired denominators
can reuse clean cells. Count the 200 unique clean rollouts separately when
reporting total 13,400-episode success rates. RR may exceed one; raw values
should not be clipped or smoothed.
