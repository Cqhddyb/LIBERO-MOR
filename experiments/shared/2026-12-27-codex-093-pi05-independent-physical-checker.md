# Codex 093 / Pi0.5 independent checker preregistration

## Question

Can the 24 Codex-063 Pi0.5 full-process traces be assigned independent
strict/strict20/relaxed/weak labels without treating the original evaluator's
`env.check_success()` field as the score owner?

## Design

- parse formal goals from the immutable task BDDL;
- normalize region names to contact-monitor instances;
- replay exact actions with the existing CPU/no-render environment;
- record goal trace and finger-contact trace per frame;
- score with the audited contact-hygiene semantics;
- compare terminal state digests only as replay parity evidence.

## Acceptance

- no sealed `libero_object` task 7--9 is read or scored;
- no official success field is imported into strict labels;
- all 24 execution-valid traces can be replayed or are explicitly `invalid`/`NC`;
- every row contains independent goal/contact evidence and four diagnostic fields;
- `physical_trials=0`, `model_scores=0`, and `official_score_imported=false` remain true;
- the output is committed separately from the original Codex-063 experiment.

## 2026-12-27 result

The independent checker ran on `5090-15` with `CUDA_VISIBLE_DEVICES=""` and no
renderer:

- `24/24` execution-valid rows replayed;
- `24/24` terminal simulator digests exactly matched the recorded terminal
  states;
- independent `strict = 0/24`;
- independent `relaxed = 0/24`;
- `strict20 = NC/not_followed` for `24/24` (no qualifying strict prefix);
- independent `weak = 24/24` (formal goal conjunction reached at least once);
- parsed task-semantics manifest SHA-256:
  `8352e7bb46deb584a89019bc18975de61a0dffb36dbdf7209cd23df7b7c4f414`;
- `physical_trials=0`, `model_scores=0`, `official_score_imported=false`.

This is a substantive correction to the original Codex-063 observation
`24/24` success: the old success field cannot be promoted to strict benchmark
success. The rows are retained as score-free independent-checker evidence until
wrapped into the common admission and Diagnostic Card pipeline.
