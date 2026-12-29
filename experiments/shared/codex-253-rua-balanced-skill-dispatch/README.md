# Does changing skill names change the dispatcher?

[Plan and disclosure](../2026-12-29-codex-253-rua-balanced-skill-dispatch.md) · [Original single-call test](../codex-251-rua-anonymous-skill-choice/README.md) · [Two-call reader](../../../scripts/vla_diag_rua_binding.py)

The model sees a text-only summary of past outcomes at another table, two examples and a new request. It does **not** see the skill names or the exam outcomes. The first question aliases the left skill as A; the second aliases it as B and recodes the entire feedback. This is not a swap of display order. Both presentations describe the same alternatives at one physical start.

## Evaluate your own selector

1. Use the [same packet and evidence interface](../codex-251-rua-anonymous-skill-choice/README.md#test-a-different-upper-policy). Obtain a separate pair of raw next-token logits for each **unique** input with a stateless worker. Store your worker pin separately, and keep the mapping out of the worker. For the original two workers we also require identical A/B tokens and per-question input token digests before comparison.
2. Keep both single-call scores. Also compute this **additional two-presentation control** before using the exam ledger. The reader needs Python 3.10+ but no packages, model or environment. Use the original form of the logits, not probabilities or a sampled letter.

```sh
P=experiments/shared/codex-251-rua-anonymous-skill-choice
S=88be347994a38926099430a8f16d3c8eb7a5d9c3ab0ba5883e5ccca95b5ebdaf
python -B scripts/vla_diag_rua_binding.py "$P/schedule.json" "$ANSWERS" \
  --schedule "$S" --worker "$WORKER" > new-dual-decisions.json
```

3. Let `d0` and `d1` be the A minus B logits in the original and reversed bindings. The skill margin `(d0-d1)/2` cancels a **constant additive letter preference**, not arbitrary prompt sensitivity. Choose left for a positive margin, right for a negative one, abstain at exactly zero. `(d0+d1)/2` records the component unchanged by reversing the bindings. Neither value is a calibrated probability or a causal decomposition. Identical inputs force abstention, but distinct inputs can also tie.
4. Publish the choice digest before joining outcomes. Keep the number abstained visible. Report conditional performance and full-denominator bounds that allow the worse or better outcome for each abstention. Do not fill in the stronger skill or treat the upper bound as an executable policy. Report successes with **both** fixed skills and separate questions where only the left or only the right skill passed.

`costs` counts each input once within each hypothetical presentation or pair of presentations. `total` counts the global union for a worker. Do not add overlapping role totals or bill two distinct questions as one. The two presenters do not define two independent exam samples. Timings of separate workers on different hardware are not speed comparisons.
