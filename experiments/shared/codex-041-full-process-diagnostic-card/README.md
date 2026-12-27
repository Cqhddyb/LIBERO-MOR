# Codex 041: canonical full-process Diagnostic Card contract

## Purpose

The benchmark has already accumulated strict/strict20/relaxed scoring, event
traces, OOD manifests and real-clock measurements in separate evaluators. This
experiment makes the public output backend-neutral: one card can be generated
from native VLA, RoboTwin/WAM, or RUA episode receipts without changing the
physical checker or silently changing a denominator.

## Contract

`full_process_card.py` validates one episode record with explicit fields for:

- strict, strict20, relaxed and weak success;
- route, first grasp, transport, release, drop, regrasp, recovery and terminal hold;
- wall clock, simulator clock, policy wait and latency quantiles;
- clean/ID/OOD/robustness split and OOD axes;
- `NC`, `not_run` and `invalid` states;
- trajectory, checker, manifest and optional replay SHA-256 receipts.

The aggregator keeps separate denominators. In particular, `strict20` is only
denominated over episodes with an eligible strict-20 follow-up, and NC or
missing timing is never converted to a zero.

This is an evaluator/serialization contract, not a new score and not a change
to the frozen `EXPERIMENT_PLAN.md`. It does not read sealed `libero_object` tasks
7--9 and does not run a policy or GPU job.

## Verification

```powershell
python -m unittest discover -s experiments/shared/codex-041-full-process-diagnostic-card -p "test_*.py" -v
python scripts/vla_diag_full_process_card.py --contract
```
## Optional availability information (Codex 096)

For NC/not-run rows, `trajectory_sha256` and `checker_sha256` may be null;
`manifest_sha256` remains mandatory. No synthetic receipt is needed.
`build_card(..., event_eligibility={name: [episode_id, ...], ...})` can limit
an event to applicable, instrumented, scored episodes. Include every event
name. An empty list yields 0/0 (null rate); event values outside the listed
set must be null. Conditional rates use the intersection with the preceding
event. No eligibility argument leaves the original denominators unchanged.
