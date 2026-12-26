# Codex 067 · RoboRSIBench ASPIRE condition profile

## Decision

Use the documented RoboRSIBench/ASPIRE interface as the **RUA execution
front-end**, not as the VLA-Diag scorer.

ASPIRE gives us a mature policy boundary and useful provenance:

- `Policy(BasePolicy)` plus the documented `policy.py` tree;
- the reproducible `plan -> run -> inspect` lifecycle;
- explicit Playground, Direct Exam and Transfer Exam phases;
- service, model-usage and frozen-skill evidence;
- host APIs for observation, planning, action and model calls.

VLA-Diag remains the owner of the benchmark semantics:

- hidden host-side condition injection and paired clean references;
- strict, strict20, relaxed and weak-success outcomes;
- failure-stage and recovery events;
- real/sim clock and policy-wait timing;
- independent physical checking and CPU/no-render replay;
- all score denominators and the rule that `done()`/official ASPIRE scores
  never become VLA-Diag scores.

This keeps RUA comparable to VLA/WAM without pretending that a coding-agent
self-declaration is an independent physical measurement.

## What this adds to the existing ASPIRE packages

Codex 049/051/056/058/060/062/064/066 already cover the policy preflight,
worker IPC, API conformance, card bridge, runner, evidence gate and lifecycle
matrix. Codex 067 adds the missing **host-owned perturbation profile**:

1. every non-clean condition is paired with a clean reference;
2. the condition label is hidden from the policy;
3. the perturbation boundary is explicit (`observation`, `task_input`,
   `execution`, `world`, or `task_scene`);
4. each exam row carries the independent-checker, replay, timing and evidence
   gates needed for admission;
5. Transfer Exam rows carry a declared source-exam dependency;
6. the profile stays score-free until a real policy bundle and all evidence
   gates exist.

## Initial condition set

| Condition | Host boundary | Diagnostic purpose |
| --- | --- | --- |
| `clean` | none | paired reference |
| `vision_occlusion` | camera frame | sensor dependence / failure stage |
| `language_paraphrase` | instruction text | language grounding |
| `language_ambiguity` | instruction text | clarification or abstention |
| `proprio_dropout` | robot state | proprioceptive dependence |
| `action_delay` | action acknowledgement | real-time control / recovery |
| `environment_intervention` | mid-episode object pose | recovery / memory |
| `ood_unseen_object` | held-out object identity | OOD generalization |

The last condition is only executable when the task contract proves that the
object is held out from the policy's declared exposure. It is not a claim that
ASPIRE's scene bank is automatically OOD.

## Compile a score-free profile

```powershell
python experiments/shared/codex-067-rua-aspire-condition-profile/aspire_condition_profile.py `
  --scene supermarket --target A1 --seeds 0 1 `
  --conditions vision_occlusion language_paraphrase action_delay `
  --policy-root C:\path\to\RoboRSIBench\policy\aspire `
  --runtime-launcher C:\path\to\RoboEvolve\script\launch\roboevolve-python.sh `
  --output-root C:\path\to\runs\aspire `
  --out artifacts/rua/codex-067/condition_profile.json
```

The generated receipt deliberately reports:

```json
{
  "physical_trials": 0,
  "model_scores": 0,
  "official_score_imported": false,
  "sealed_holdout_touched": false
}
```

A real run still needs a trusted RoboRSIBench policy bundle, the pinned ASPIRE
upstream, service-health receipts, isolated worker evidence, the independent
VLA-Diag checker, and CPU/no-render replay.

## Current blocker

The public documentation describes the policy layout and commands, but this
checkout does not contain a usable `plugin/RoboRSIBench/policy/aspire` bundle.
Therefore Codex 067 is an integration contract and launch profile, not a real
RUA result. Do not report a physical RUA score until the bundle is supplied and
passes Codex 049 preflight.
