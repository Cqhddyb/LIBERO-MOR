# Codex 358 · Open-RUA Hybrid execution conformance

- **Date:** 2026-12-31 (UTC+8)
- **Status:** score-free contract; no model, simulator or GPU run
- **Input:** user-provided HomeParty Open-RUA Hybrid report plus the public
  RoboRSIBench/ASPIRE integration surface

## Rationale

HomeParty's report makes four benchmark-relevant engineering points: whole-body
continuous actions avoid information loss; a shared camera cache is needed to
keep the real execution budget honest; direct brain control, delegated
sub-skills and control hand-back must be observable; and multi-instance /
compatibility failures must be separated from model failures. The public ASPIRE
lifecycle further gives a concrete Playground versus Exam boundary and a
monotone budget rule.

Codex 358 turns those lessons into an execution-facing conformance layer rather
than another synthetic success fixture. It does not claim that an adapter has
solved a physical task.

## Acceptance

- 10 CPU unit tests pass.
- `Policy(BasePolicy)` manifest, action and camera digests are pinned.
- Direct and Hybrid paths are compared only in matched cells.
- Fresh one-read camera packets, end-to-end clock accounting and explicit
  brain/cerebellum hand-back are enforced.
- Playground-only revise/repeat and Exam restrictions are enforced.
- Unknown execution cannot continue or open a denominator.
- Sealed `libero_object` tasks 7--9 remain untouched.

## Evidence boundary

This commit creates no physical trial and no new score. It is a prerequisite for
the next real Open-RUA Hybrid pilot; that pilot still needs an independently
registered task cell, a real external adapter receipt, strict/strict20 physical
checking and CPU/no-render replay.
