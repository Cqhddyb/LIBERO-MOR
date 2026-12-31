# Codex 357 · RoboTwin FastWAM candidate-card provenance integration

- **Date:** 2026-12-31 (UTC+8)
- **Status:** score-free candidate extension; no new physical trial
- **Reason for registration:** the initial local candidate-card build exposed a
  denominator bug (`0/1` for unobserved process events). This revision makes
  unobserved events `0/0`, extracts only the trace-instrumented terminal-hold
  boundary, and binds the CPU replay to the recomputed action/geometry archive.

## Evidence boundary

- Reuses Codex 052 FastWAM `lift_pot / demo_clean / seed=0` and Codex 106
  CPU/no-render replay; it does not launch a policy or simulator trial.
- `candidate_score_eligible=false`, `main_denominator_included=false`,
  `physical_trials=0`, `model_scores=0`.
- The official evaluator flag is not imported into the card score.
- No training exposure ledger exists, so the candidate card records
  `seen_status=unknown`.
- The sealed LIBERO object tasks 7--9 are not touched.

## Checks

- Recompute `archive106.audit()` from the pinned LF-normalized trace and require
  exact equality with `archive.json`.
- Require replay `actions_sha256 == archive.actions_sha256` and
  `matched_prefix_sha256 == archive.geometry_sha256`.
- Require the only observed process event, `terminal_hold`, to begin at
  physical frame 8039; route/grasp/transport/release/drop/regrasp/recovery stay
  unobserved.
- Builder and four regression tests pass locally.

This is an audit correction and provenance integration, not evidence for a new
RoboTwin score or a claim about training coverage or architecture.
