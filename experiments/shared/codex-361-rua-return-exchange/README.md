# Does the first choice follow the hand-back, or only the instruction?

[Design](../2026-12-31-codex-361-rua-return-exchange.md) · [Reader](exchange361.py) · [Text-only control](control.json) · [Original transfer protocol](../codex-332-rua-tabletop-transfer/README.md)

For a reset and an instruction let `L` and `R` be the two actual first deliveries. From each of those starts we already have an independently measured wait and retry branch, keeping B's destination as requested. Compare the two original choices `(aL, aR)` with `(aR, aL)` on those **same recipient paths**. Neither the instruction nor the destination moves. A constant action gives exactly the same outcomes. An opposite pair can help, hurt or have no effect. An invalid answer gets no credit on its assigned side. This is not an intervention on the model's visual input or a new rollout.

Only a subset of pairs require waiting on the already-correct delivery and retrying on the wrong one. `aligned` means both first choices were correct on those pairs; `reversed` means both were wrong. There is no such directional attribution when either placement is unresolved. The unconfirmed positions stay in the overall 640. `actual_to_assigned` changes from the actual endpoint to the lookup with the requested B and the same first decision. `text_to_assigned` compares the precommitted rule and a supervisor **both supplied with B**. Do not rank the text control against an end-to-end participant. Time and terminal claims are not modeled here.

## Rebuild the negative control without a participant

```sh
D=experiments/shared/codex-361-rua-return-exchange
python -B -I -S "$D/exchange361.py" --verify "$D/control.json"
python -B -I -S -m unittest discover -s "$D"
```

The [frozen instruction-only rule](../codex-324-rua-text-baseline/README.md) produces 486 waits and 154 retries. All 320 pairs repeat a decision so exchange changes **zero** outcomes. With B supplied it gets 384/640 strict completions and passes both sides in 69/320, yet has no aligned switch in the 57 necessary pairs (10 object pairs). The corresponding witnessed total is 310/640 with 0/127 necessary pairs (30 object pairs). Four pairs include an unconfirmed first placement. These are checks of the rule and the measurement, not new model results.
