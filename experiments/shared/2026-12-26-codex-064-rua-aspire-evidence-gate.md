# Codex 064 - RoboRSIBench ASPIRE evidence gate

## Decision

The public RoboRSIBench ASPIRE interface is suitable as the RUA execution front-end for VLA-Diag. It should be used to supply a mature policy lifecycle and provenance record, while VLA-Diag remains the owner of physical checking, strict/strict20/relaxed/weak scoring, replay, and the final denominator.

The following ASPIRE artifacts are imported as evidence only:

- plan -> run -> inspect and explicit direct/transfer protocol labels;
- the pinned Policy(BasePolicy) policy tree and upstream revision;
- Playground versus frozen Exam lifecycle;
- behavior/frozen-manifest.sha256 plus downstream skill-read evidence;
- model-usage.json with by_source.gateway versus by_source.policy boundaries;
- ports.json and manual SAM3/Contact-GraspNet health receipts;
- run declarations (done, give_up, timeout, crash).

api.done() and the official RoboRSIBench score are never treated as VLA-Diag success. The required score path remains:

    ASPIRE evidence gate
     -> independent VLA-Diag checker
     -> strict / strict20 / relaxed / weak
     -> contact + terminal hold audit
     -> CPU/no-render replay
     -> Codex 058 Diagnostic Card bridge

## Implementation

Added:

    experiments/shared/codex-064-rua-aspire-evidence-gate/

The gate is fail-closed and checks:

1. Codex 049 preflight and the official ASPIRE upstream hash;
2. plan/request binding and an explicit Transfer source dependency;
3. no Exam reset/skill-write/coordinator operations;
4. frozen manifest and a matched downstream skill read for Exam;
5. no double-counting of gateway and policy model requests;
6. healthy SAM3/Contact-GraspNet services on distinct ports;
7. immutable score boundary (physical_trials = 0, model_scores = 0, no official score import).

A passed receipt is named ready_for_independent_checker, not scored.

## Evidence boundary and next physical run

This code adds no physical trial and does not alter frozen native LIBERO denominators. Once a trusted RoboRSIBench checkout is available, the first real RUA run should be:

1. one non-sealed Playground seed to build/inspect the skill;
2. one frozen Direct Exam seed with the manifest and downstream read proof;
3. one Transfer Exam seed that explicitly references its source Playground;
4. one recovery/robustness condition using the same independent checker;
5. only then expand seeds/tasks and compare with a second RUA agent.

libero_object tasks 7--9 remain untouched.

## Verification

- Codex 064 tests: 6/6 OK.
- ASPIRE contract suite (Codex 033, 038, 049, 058, 060, 062, 064): 34/34 OK.
- No real RoboRSIBench checkout was available in this turn; no physical RUA score is claimed.
