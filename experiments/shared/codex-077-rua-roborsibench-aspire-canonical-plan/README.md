# Codex 077 · RoboRSIBench/ASPIRE canonical protocol plan

This experiment records the **public RoboRSIBench/ASPIRE interface as an
execution front-end** for VLA-Diag RUA.  It does not claim that a policy bundle
is present and it does not create physical trials.

## What was verified from the official docs

- ASPIRE enters through `policy.py:Policy(BasePolicy)`.
- The required policy tree includes `policy.py`, `upstream/`,
  `aspire_runtime/`, `prompts/`, and `ports.json`; the documented upstream is
  pinned to commit `fa00f0ef2bc1d91d594b9aa502c22133c9f538f7`.
- SAM3 and Contact-GraspNet are host-started services, using distinct ports
  (the documented defaults are 8114 and 8115).
- The outer lifecycle is `plan -> run -> inspect`.
- The canonical task table is 30 tasks: 10 each in supermarket, kitchen, and
  lab.  Zero-shot and Direct cover all 30 tasks; Transfer covers B1--B3 and
  C1--C2 in each scene (15 tasks).
- Two independent exam seeds are required for a matched protocol comparison.

The source pages are recorded in the generated manifest.  The repository's
RUA score boundary remains strict: Playground is never score-eligible, official
RoboRSIBench declarations are evidence only, and VLA-Diag still owns hidden
condition injection, physical checking, timing, CPU/no-render replay, final
denominators, and Diagnostic Cards.

## Generate the score-free artifacts

```powershell
python experiments/shared/codex-077-rua-roborsibench-aspire-canonical-plan/canonical_task_manifest.py `
  --out artifacts/rua/codex-077/aspire_canonical_manifest.json

python experiments/shared/codex-077-rua-roborsibench-aspire-canonical-plan/batch_command_builder.py `
  --policy-root C:\path\to\policy\aspire `
  --runtime-launcher C:\path\to\roboevolve-python.sh `
  --output-root C:\path\to\runs\codex-077 `
  --out artifacts/rua/codex-077/aspire_batch_commands.json
```

The second command produces nine shell-free command groups (three protocols ×
three scenes).  It is a plan-only receipt; it does not invoke `roborsibench`.
Once a real bundle is available, the required execution order remains:

```text
Codex 049 preflight
→ SAM3/Contact-GraspNet health receipt
→ RoboRSIBench plan/run/inspect
→ Codex 064 evidence gate
→ host-owned condition receipt
→ independent VLA-Diag checker
→ CPU/no-render replay
```

## Tests

```powershell
python -m unittest discover `
  -s experiments/shared/codex-077-rua-roborsibench-aspire-canonical-plan `
  -p "test_*.py" -v
```

## Current status

This commit upgrades the previous one-task candidate plan to the documented
30/30/15 protocol scope.  It is still **protocol planned / bundle blocked**:
there is no locally verified `policy/aspire` bundle, so no GPU launch or RUA
score is reported.
