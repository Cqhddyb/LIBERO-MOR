# Codex 036 / AT12: RoboRSIBench ASPIRE interoperability for VLA-Diag RUA

## Question

Can the RoboRSIBench ASPIRE interface be used to make our RUA evaluation more
realistic and reproducible without importing ASPIRE's task score or allowing
the external runtime to control the VLA-Diag denominator?

## Decision

Yes, but only at the policy and lifecycle boundary. ASPIRE contributes a
credible external policy shape (`Policy(BasePolicy)`), Playground-to-Exam
workflow, host-authorized observations, bounded action receipts, and explicit
model-usage accounting. The VLA-Diag host still owns LIBERO observations,
action admission, physics, Check, strict/strict20 scoring, replay, and all
denominators.

The official `roborsibench plan/run/inspect` commands are useful for package
and transfer smoke checks. They are not a VLA-Diag result because they run the
RoboRSIBench protocol and task bank. A VLA-Diag RUA score requires a separate
trusted-host Exam receipt on a non-sealed LIBERO task.

## Implementation

- `experiments/shared/codex-036-rua-aspire-interop/aspire_run.py`
  - emits and validates the documented run command plan;
  - checks output/policy separation;
  - requires manual service-health and external IPC receipts;
  - admits exactly one trusted Exam seed into a separate RUA pilot receipt;
  - generates a RUA diagnostic card without touching native VLA data.
- `scripts/vla_diag_aspire_run.py` provides the repository CLI.
- `test_aspire_run.py` covers command shape, sealed-task rejection, service
  failure, non-agent declarations, receipt integrity, and card separation.

## Current status

The implementation and synthetic contract tests are complete. This commit
does not claim a real RUA run. The external ASPIRE policy tree, real worker IPC
receipt, manual SAM3 / Contact-GraspNet health receipts, and trusted-host
physical pilot remain required inputs.

The current evidence boundary is explicit:

```json
{
  "official_aspire_score_claimed": false,
  "native_vla_leaderboard": false,
  "physical_trials": 0,
  "model_scores": 0
}
```

## Verification

```text
python -m unittest discover -s experiments/shared/codex-036-rua-aspire-interop -p "test_*.py" -v
python scripts/vla_diag_aspire_run.py --contract
```

No GPU, external service, sealed task, or official ASPIRE run is started by
this step.
