# Did the model receive supervision for one target but not the other?

[Study log](../2026-12-28-codex-148-target-pair-gate.md) · [Stage-bound checker](../../../scripts/vla_diag_target_pairs.py) · [Screening ledger](screen.json) · [Earlier operator-only gate](../codex-084-ood-exposure-provenance-gate/README.md)

## Result on the existing fine-tuning experiment

```sh
D=experiments/shared/codex-148-target-pair-gate
python "$D/screen148.py"
python -m unittest discover -s "$D"
```

[146](../codex-146-supervision-exposure/README.md) held the target fixed and
changed its layout. Here the necessary first check holds the recorded layout
and source start fixed and changes the requested target. **Both targets were
supervised in all 1,440 comparisons** (24 checkpoints × 30 shared starts ×
two layouts). None can qualify as a supervised-target holdout in either
direction. We stop there: no reconstruction of physical geometry, no new
inference, and **no unseen-target SR**. These are the same 2,880 validation
requests regrouped, not a second dataset.

The old v1 declarations did not join the two targets to the same model or
checkpoint. Synthetic controls exposed false admission even for operator-only
evidence, unrelated targets, two different models or an unknown second
target. v1 now treats a declaration as a declaration and cannot grant an
object claim. A recomputed report hash cannot override this boundary.

## Check a new submission (one checkpoint and one stage per file)

```sh
python scripts/vla_diag_target_pairs.py experiments/shared/codex-148-target-pair-gate/synthetic.json \
  --pin 826ddb3471fde02a44fa37df651bbd96d4c5fa98dac8e1e62ba173589093be86
```

This [positive control](synthetic.json) is **synthetic**. It yields one
eligible supervised-target contrast and zero model scores. For a real run:

1. Have an independent reviewer audit the actual sampler, training-stage
   boundary, checkpoint digest, ID vocabulary and completeness. Use normalized
   object IDs, not synonyms. Count the supervised action target, not every
   object shown. Aggregate positive sampled positions for each example.
2. Bind the evidence to the evaluation manifest. The control and candidate
   must share the same model, weights, stage, source start, scene layout,
   geometry commitment, action template, seed, tick budget and frequency.
   Provide both IDs and both target names. Keep the condition hidden. All
   requests must be used exactly once. Do not substitute a held-out operator.
3. Supply an **independently committed** SHA-256 of canonical JSON, using
   `scripts.vla_diag_supervision.digest` (sorted keys, compact ASCII JSON,
   no LF). Do not obtain a fresh pin from an untrusted submission at scoring
   time. The checker compares embedded data, never fetches evidence URIs.
4. Report `held_out_as_stage_target` only when the complete stream contains
   the control target for the action template but never supervises the
   candidate as a target for **any** template, and the evaluation start was
   not sampled. Incomplete coverage gives `unknown`. Different checkpoints,
   leaked condition labels or mismatched controls fail the input check.

This checks the **internal consistency** of the pinned evidence. A hash alone
cannot establish a true training history, equivalent difficulty, independent
physical success, unseen visual identity, or an architectural explanation.
