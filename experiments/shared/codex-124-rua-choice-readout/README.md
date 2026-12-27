# A fixed button and a fixed action can have identical accuracy

[Registration](../2026-12-27-codex-124-rua-choice-readout.md) · [Unchanged native test](../codex-123-rua-visual-switch/README.md) · [Auxiliary card](card.json)

This diagnostic requires access to model scores. **Do not replace free-generation
results with these answers.** For an agent without logits this track is unavailable,
not zero. Both runs use the exact [48 inputs](../codex-123-rua-visual-switch/inputs.json)
per model, including the 24 main questions, 12 receiver questions, four unique
grey controls and eight privileged previews. The original outputs are not parsed
again. A new forward pass at the answer position compares the raw scores of the
single tokens `A` and `B` (32 and 33 here), without leading spaces. A tie is
invalid. No controller acts on these choices.

| Planner | Native valid | Restricted correct | Button A / B | Open / keep | Both images correct with fixed text | Both button orders correct |
|---|---:|---:|---:|---:|---:|---:|
| [2B](2b.json) | 0/24 | 12/24 | 24 / 0 | 12 / 12 | 0/12 | 0/12 |
| [8B](8b.json) | 24/24 | 12/24 | 12 / 12 | 0 / 24 | 0/12 | 6/12 |

- The smaller model now has valid choices but always prefers the first button.
  Even when asked only for the receiver, it always selects A (6/12). A separate
  next-token pass does not establish the exact content of the prior invalid
  generations. No valid native choice exists for an agreement comparison.
- The larger model always prefers keeping the package. The readout agrees with
  its 24 valid native choices. It gets 7/12 receiver and 6/8 privileged preview
  questions right, versus 6/12 and 4/8 for the smaller model.
- Both models' restricted choices match the corresponding four reused blank-view
  choices on all 24 main conditions. Each model has 0/12 correct pairs under an
  instruction reversal. Neither discovery establishes which features were used,
  nor a causal explanation about training, scale or architecture.

## Continuous evidence before the decision threshold

For a given physical state and request let `d = logit(A) - logit(B)`. Compare
`(d_open_first - d_keep_first) / 2` across the two states. A positive difference
between the state where opening is right and the state where keeping is right
counts as a correct ordering. A constant additive button preference cancels;
order-dependent effects need not cancel. For each planner the three groups × two
requests gave **3 correct, 3 reversed, 0 tied**. These are related conditions,
not evidence that the continuous scores generally lack visual information.

## Recount

```sh
D=experiments/shared/codex-124-rua-choice-readout
python "$D/card124.py"
python -m unittest discover -s "$D"
python scripts/vla_diag_rua_audit.py
```

The recount requires Python 3.10+, NumPy and Pillow, not a GPU. It checks the
123 ledgers, question, image and text digests, per-question input token counts,
[worker](infer124.py) code, model revisions, deterministic synthetic probes and
[pilot commitments](pilots.json). It does not rerun the checkpoints. The 96
forward passes were CPU-only, eight threads per model, BF16 and SDPA, and did
not add new tasks, autonomous episodes, or free generations. Machine times are
not comparable. Keep the [restricted scorer](score124.py) separate from the
[deployed answer contract](../codex-123-rua-visual-switch/card123.py).
