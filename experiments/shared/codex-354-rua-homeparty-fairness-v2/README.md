# Codex 354 · HomeParty-informed RUA benchmark protocol v2

This is a **score-free benchmark contract upgrade**, not a physical result and
not a claim about HomeParty's private implementation.  It absorbs only the
engineering lessons visible in the user-provided report and the public
RoboRSIBench/ASPIRE integration surface:

1. **Continuous full-body action is the unit of comparison.** A policy cannot
   silently replace a continuous vector with a skill id or a lossy primitive.
2. **Observation acquisition is measured, not hidden.** Each tick has one fresh
   immutable camera/observation packet shared by brain and cerebellum. Cache
   hits are recorded separately from physical reads; the cache policy is part
   of the matched-cell key.
3. **The real control clock is end-to-end.** Camera acquisition, brain calls,
   cerebellum/delegation, and dispatch are all charged to the same clock.
4. **External RUA lifecycle is a benchmark input.** `policy.py` /
   `Policy(BasePolicy)` identity, observation permissions, service/runtime
   revisions, reset semantics, and no-budget-replenishment are pinned.
5. **Compatibility is NC, not zero.** An action/observation/camera mismatch is
   explicitly reported as `NC` and excluded from the denominator rather than
   being misreported as a failed model.
6. **The score boundary stays independent.** A valid adapter trace is not a
   task score; physical check and CPU/no-render replay remain mandatory.

## Scope

- Pure Python validation and synthetic trace tests only.
- No model checkpoint, service, GPU, simulator, or physical trial is started.
- No access to `libero_object` tasks 7--9.
- No change to the frozen `EXPERIMENT_PLAN.md`, frozen denominators, or Stage
  8/9 evidence.

## Deliverables

```text
experiments/shared/codex-354-rua-homeparty-fairness-v2/
  README.md
  rua_benchmark_protocol_v2.py
  test_rua_benchmark_protocol_v2.py
  profile.json
```

The module is intended to sit **between** an external policy adapter and the
existing Codex 350/351 contract.  It adds lifecycle/cache/compatibility gates;
it does not replace the existing handback ownership checks.

## Acceptance

- Continuous vector and full channel schema: positive and skill-only/NaN/
  dimension mismatch negatives.
- One-capture shared packet: positive cache-hit case plus stale frame,
  cross-instance, unauthorized key, and extra physical-read negatives.
- End-to-end clock: undercounted acquisition or dispatch is rejected.
- ASPIRE-shaped lifecycle: `Policy(BasePolicy)` manifest, same-seed reset and
  monotone budget; reset cannot restore budget.
- Compatibility mismatch returns `NC` with no numeric zero.
- Unknown execution is terminal, non-retryable and non-scoreable.
- All tests pass on CPU with no external imports.\n- Manifest preflight emits `admissible_score_free` only when task, action, camera,\n  policy, runtime and service digests agree.

## Relationship to future physical RUA trials

This commit only raises the admission bar. A future execution experiment must
still register unique trial keys, freeze a task/observation/action manifest,
run score-free subprocess smoke, collect host/service health receipts, perform
independent strict/strict20/relaxed/weak physical checks and CPU/no-render
replay, and append results without reusing unknown trials.

