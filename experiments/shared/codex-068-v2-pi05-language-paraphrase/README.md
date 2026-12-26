# Codex 068 · Pi0.5 lexical language generalization

## Purpose

Run the first **real-weight** language-generalization extension after Codex 063:
Pi0.5 is evaluated on the same init-state cell with the original instruction
(clean control) and the v2 `paraphrase/easy/seed_index=0` instruction variant.

This is deliberately an extension and does not modify the frozen P0 manifest or
Table 1–3 denominators.

## Frozen selection

- `libero_spatial`, `libero_object`, `libero_goal`, `libero_10`;
- source task IDs `0, 1, 2` in each suite (12 source tasks);
- one `paraphrase/easy/seed_index=0` entry per source task;
- evaluator-generated paired clean control for each entry;
- 24 total rollouts, with shared BDDL/init state/policy seed within each pair;
- `libero_object` tasks 7–9 remain untouched.

The manifest is derived from the frozen v2 manifest and passes the repository's
`multimodal_manifest.validate_manifest` before launch.  It uses the existing v2
paraphrase operator so the environment-side perturbation implementation is not
silently replaced by a string-only rewrite.

## Execution

The remote launch uses the already admitted Pi0.5 OpenPI checkpoint and the
same CPU/no-render replay path as Codex 063.  The evaluator must record the
original and perturbed instruction, paired state, policy seed, runtime and
checker provenance.  Observed `env.check_success()` is not a strict score;
strict/strict20/relaxed/weak remain null until an independent checker and replay
receipt are attached.

```powershell
python experiments/shared/codex-068-v2-pi05-language-paraphrase/build_language_manifest.py
python -m unittest discover `
  -s experiments/shared/codex-068-v2-pi05-language-paraphrase `
  -p "test_*.py" -v
```

## Status before remote launch

- Plan and manifest builder are committed before any remote rollout.
- No physical trial is admitted by this package yet.
- The first launch target is `5090-15`; GPUs and disk must be rechecked at
  launch and no other user's process may be disturbed.
