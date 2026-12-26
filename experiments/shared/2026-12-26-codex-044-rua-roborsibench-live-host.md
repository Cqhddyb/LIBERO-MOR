# Codex 044: live RoboRSIBench-ASPIRE worker to VLA-Diag host

## Status

`planned` · 2026-12-26 (UTC+8) · no physical trials started

## Motivation

The public RoboRSIBench ASPIRE interface provides a mature policy lifecycle:
`Policy(BasePolicy)`/`run_policy`, authorized observation reads, bounded action
receipts, Playground-to-Exam freezing, autonomous declarations, and separated
model-use accounting. Existing VLA-Diag code validates these surfaces and builds
score-free bindings, but it does not yet execute a real external worker against
the LIBERO host. This step closes that execution gap without importing the
official RoboRSIBench scorer or changing the native VLA denominator.

## Scope

Build a minimal, fail-closed live host bridge that:

1. accepts a pinned official-format ASPIRE policy tree and verifies its manifest;
2. exposes only the VLA-Diag task's authorized `read` keys and action groups;
3. translates worker actions into VLA-Diag host requests with request IDs,
   admitted/executed-step receipts, frame references, and wall-clock timing;
4. enforces Playground versus Exam lifecycle restrictions and `agent` versus
   `adapter` declaration provenance;
5. records gateway/policy model usage without double counting;
6. emits a score-free pilot trace that the existing independent Check, full
   process Diagnostic Card, and CPU replay can consume.

The first run profile is one non-sealed LIBERO task and one bounded Exam seed.
The bridge must be usable without reading, rendering, generating prompts for,
training on, or evaluating `libero_object` tasks 7--9.

## Non-scope / invariants

- No change to `EXPERIMENT_PLAN.md`.
- No change to frozen historical denominators, Stage 8/9 artifacts, or native
  VLA leaderboard tables.
- No use of the official RoboRSIBench/ASPIRE success score as VLA-Diag success.
- No startup or mutation of third-party SAM3/Contact-GraspNet services by the
  evaluator; service health remains an explicit external receipt.
- `api.done()` and `api.give_up()` remain declarations only. VLA-Diag's
  independent Check owns strict, strict20, relaxed, weak, recovery, contact,
  replay, and final denominator decisions.
- No execution on the excluded nodes
  `5090D-2/3/4/5`, `5090-12/13/14`.

## Planned artifacts

```text
experiments/shared/codex-044-rua-roborsibench-live-host/
  README.md
  roborsi_live_host.py
  test_roborsi_live_host.py
  contract.json
```

The implementation will reuse the existing `codex-033`, `codex-036`,
`codex-038`, `codex-040`, and `codex-041` contracts rather than duplicate their
scoring logic.

## Acceptance gates

### Code / contract gate

- deterministic unit tests cover authorized reads, atomic permission failure,
  action receipt arithmetic, phase restrictions, declaration provenance,
  model-ledger uniqueness, sealed-task rejection, and digest verification;
- the checked-in contract reports zero physical trials and excludes the native
  VLA leaderboard;
- all existing ASPIRE and full-process tests remain green.

### Live IPC gate

- a real `Policy(BasePolicy)` worker connects to the host;
- at least one authorized observation and one bounded action are executed;
- the host receives and validates the worker's final declaration;
- the persisted trace includes the policy tree revision, host revision, task
  cell, request IDs, frame references, timing, and evidence digests.

### Physical pilot gate (later step, not part of this plan commit)

A physical RUA result is admitted only after the live IPC gate, manual service
health receipt, independent VLA-Diag Check, strict/strict20/relaxed/weak card,
terminal replay, and CPU/no-render replay all pass. Until then this experiment
must report `physical_trials = 0` and `model_scores = 0`.

## Resource plan

Use only a non-excluded server with enough disk for the external policy/runtime
and one bounded smoke. Do not stop or move unrelated processes. No GPU is
required for the contract gate; GPU use begins only after a real policy tree and
worker IPC are present.

## Rollback

The change is isolated to the new `codex-044` directory and its experiment
record. If the live bridge is rejected, remove only this experiment's files in a
follow-up commit; existing ASPIRE contracts and all native VLA artifacts remain
unchanged.

## State

`PLANNED`: no policy tree, worker IPC receipt, or physical RUA score is claimed
by this plan.

## Code-gate result — 2026-12-26 10:25 UTC+8

Implemented the host-owned execution seam in
`experiments/shared/codex-044-rua-roborsibench-live-host/`:

- `roborsi_live_host.py` provides authorized reads, bounded actions, request
  status, planner/snapshot receipts, policy evidence, model-use rollback,
  declaration provenance, Playground/Exam restrictions, timing, and a
  score-free receipt builder;
- `contract.json` records the stable host contract;
- `test_roborsi_live_host.py` covers six fail-closed cases, including atomic
  permission failure, partial action budget, sealed-task rejection, Exam
  lifecycle rejection, adapter-vs-agent declaration, and model-ledger rollback.

Verification:

```text
codex-044 tests: 6 passed
full current benchmark/RUA/extension test sweep: 68 passed
py_compile: passed
git diff --check: passed
physical_trials: 0
model_scores: 0
```

This is a host-core/code gate only. The real `Policy(BasePolicy)` socket worker,
manual service-health receipt, and physical Exam pilot remain pending and must
not be inferred from these tests.

`CODE_GATE_PASSED; LIVE_IPC_PENDING; PHYSICAL_TRIALS=0`
