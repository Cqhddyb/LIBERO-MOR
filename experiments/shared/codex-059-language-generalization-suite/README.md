# Codex 059 · language-grounding and instruction-generalization suite

This is a versioned extension protocol for the language part of the
full-process benchmark.  It is intentionally separate from the frozen v2
manifest and from the native leaderboard.  It turns language robustness into
paired, auditable questions instead of treating a few paraphrases as one
aggregate score.

The design has two layers:

- **LIBERO replay-ready layer**: same BDDL/init-state cell, semantically
  equivalent language variants, counterfactual target/relation pairs, and
  ambiguity probes.  These can reuse the VLA-Diag host once the language
  adapter/semantic checker is attached.
- **RoboTwin extension layer**: object and interaction tasks outside
  LIBERO/LIBERO-Plus (ranking, handover, dumping, tool use, stacking and
  dynamic interaction).  These remain adapter-required until the independent
  task checker and no-render replay are present.

The suite is inspired by the instruction-following emphasis in RoboLab,
RoboFollow and InstructMove, but does not import their scores or claim
benchmark equivalence.  Every variant stores a semantic contract so that
success is judged against the intended referent and relation, not string
matching.

## Probe families

1. `lexical_paraphrase`: same scene and referent, different wording;
2. `spatial_relation_counterfactual`: same nouns, swapped relation/target;
3. `referent_ambiguity`: multiple plausible candidates, requiring clarification
   or a calibrated abstention rather than a lucky fixed-slot action;
4. `compositional_instruction`: relation + object + destination clauses in a
   new order;
5. `unseen_object_name`: zero-shot noun/object substitution with the action
   structure held constant.

The manifest is `planned` and score-ineligible until the adapter, semantic
checker, strict/relaxed/weak definitions, perturbation replay and CPU/no-render
replay gates all pass.

## Verification

```powershell
python experiments/shared/codex-059-language-generalization-suite/build_manifest.py
python -m unittest discover `
  -s experiments/shared/codex-059-language-generalization-suite `
  -p "test_*.py" -v
```
