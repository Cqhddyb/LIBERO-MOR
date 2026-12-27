# Codex 090 · RoboRSIBench/ASPIRE run-evidence normalizer

## Decision

Yes: the public RoboRSIBench ASPIRE policy-library interface is useful for our
RUA suite, but it should be used as a **policy execution and provenance
front-end**, not as VLA-Diag's scorer.

This experiment adds the missing runtime-evidence normalization layer on top of
Codex 073/082/086/087:

```text
ASPIRE plan -> run -> inspect
  -> Codex 090 normalized episode receipt
  -> independent VLA-Diag physical checker
  -> CPU/no-render replay
  -> Diagnostic Card / final denominator
```

The normalizer consumes the artifacts that the public integration exposes:

- `plan.json` for protocol, phase, scene, target and seed identity;
- `report.json` for declarations and execution evidence only;
- `model-usage.json` with gateway and policy sources kept separate;
- `behavior/frozen-manifest.sha256` for the frozen-skill provenance boundary;
- a host-owned hidden-condition receipt;
- independent checker and replay receipts.

It **never** imports `policy.py`, starts SAM3/Contact-GraspNet, reads an ASPIRE
score into the benchmark, or treats `done()`/`report.json` as a VLA-Diag label.
The official success/score fields are copied only into an `official_evidence`
section and explicitly marked evidence-only.

## Why this is the right use of ASPIRE

The ASPIRE interface gives us mature, reusable boundaries that were previously
missing from a generic RUA adapter:

1. a stable `Policy(BasePolicy)` entry point;
2. a reproducible `plan -> run -> inspect` lifecycle;
3. explicit Playground/Exam provenance and frozen skills;
4. separate model gateway versus policy-side usage accounting;
5. a fixed observation/action/service contract that lets the host inject hidden
   conditions without modifying the policy.

VLA-Diag still owns the scientific semantics: paired clean references, hidden
perturbation receipts, strict/strict20/relaxed/weak success, failure and
recovery events, real/sim clock, independent physical checking, CPU/no-render
replay, and the final denominator.

## Run

```powershell
python experiments/shared/codex-090-rua-aspire-run-evidence-normalizer/aspire_run_evidence_normalizer.py `
  --run-root C:\path\to\runs\aspire-b1\transfer\supermarket `
  --condition-receipt artifacts\rua\condition\b1-seed0.json `
  --checker-receipt artifacts\rua\checker\b1-seed0.json `
  --replay-receipt artifacts\rua\replay\b1-seed0.json `
  --expected-protocol transfer `
  --expected-phase exam `
  --expected-scene supermarket `
  --expected-target B1 `
  --out artifacts\rua\codex-090\aspire-b1-seed0-normalized.json
```

For the first real pilot, keep the already-admitted run fixed:

```text
Transfer / Exam / supermarket / B1 / seeds 0, 1
clean + vision_occlusion
```

A `ready_for_vla_diag_scoring` receipt means only that all evidence gates are
present. It is not a success score. The downstream independent checker remains
the only source of strict/strict20/relaxed/weak labels.

## Current boundary

This commit is a tested adapter and does not claim a physical RUA result. The
private `plugin/RoboRSIBench/policy/aspire` bundle, live ASPIRE worker, service
health receipt and real trajectories are still required before running the
pilot. The adapter is therefore safe to commit now and use immediately when the
bundle is available.

## Verify

```powershell
python -m unittest discover `
  -s experiments/shared/codex-090-rua-aspire-run-evidence-normalizer `
  -p "test_*.py" -v
```
## Codex 097 hardening

Pass the unedited Codex 083 `c083004` receipt alongside its sibling
`condition-events.json`. A bare condition name, empty events, a mismatched
seed, stale hashes or a no-op are not evidence of delivery. Use one episode
per directory, not a root containing several seeds/phases. A Transfer
Playground is exposure only. A frozen manifest is required for Direct and
Transfer Exams; its presence is **not** proof a skill ran.

Run first without checker/replay to obtain `episode_binding_sha256` over the
identity, host receipt and official artifact digests. Both independent VLA-Diag
sidecars must then include this binding, a matching `trace_sha256` (the actual
trajectory they checked), `status: passed` and distinct `gate` values
`independent_physical_checker` and `cpu_no_render_replay`. These are **our**
fields, not a claim about the private plugin schema. They bind receipts, not
proof of true execution: separately require the live worker, service health,
trace verification and matched pairs before reporting results.
