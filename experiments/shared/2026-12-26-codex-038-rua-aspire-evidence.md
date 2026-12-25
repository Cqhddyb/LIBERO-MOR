# Codex 038: ASPIRE evidence gate for VLA-Diag RUA

## Status

`implemented`, contract-tested; no physical RUA trial is claimed by this
experiment.

## Motivation

The public RoboRSIBench ASPIRE integration has a more mature RUA lifecycle
than the earlier one-shot adapter boundary. Its useful contribution is not a
foreign task score. It is the evidence chain from Playground attempts and
skill submission to an independent Exam, together with plan provenance and
separate gateway/policy model-use accounting.

## Scope

This experiment adds a fail-closed evidence gate around the existing
`codex-036-rua-aspire-interop` pilot:

1. rebuild the official-format policy manifest from live files;
2. require `plan.json`, `model-usage.json`, and
   `behavior/frozen-manifest.sha256`;
3. verify source/dependency provenance and transfer dependencies;
4. verify the Playground frozen manifest is the exact Exam starting point;
5. reject Exam-side reset, revision replay, skill write, and manifest drift;
6. reconcile the on-disk usage ledger with the host Exam trace; and
7. emit a separate evidence-pilot receipt outside the native VLA table.

## Evidence boundary

```json
{
  "official_aspire_score_claimed": false,
  "native_vla_leaderboard": false,
  "physical_trials": 0,
  "model_scores": 0
}
```

The contract tests use a text fixture only. They do not start ASPIRE, SAM3,
Contact-GraspNet, a model gateway, or a simulator.

## Verification

```text
5/5 unittest cases passed
```

The next real-run gate is to obtain an official RoboRSIBench ASPIRE policy tree
at upstream revision `fa00f0ef2bc1d91d594b9aa502c22133c9f538f7`, launch the two
services manually, and collect the trusted host artifacts. Until those are
available, the repository must not claim a real RUA capability result.
