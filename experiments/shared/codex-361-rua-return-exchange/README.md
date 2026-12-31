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

## Complete 8B supervisor: the value of assigning the choice to the right return

[Observed end-to-end report first](../codex-332-rua-tabletop-transfer/README.md#full-qwen3-vl-8b-instruct-result--4040-blocks) · [Secondary exchange report](exchange-8b.json)

**Same number of retries, different recipients.** The same instruction led to the same first action on 260/320 pairs, opposite actions on 58 and an invalid response on two. We keep the four pairs with an unconfirmed delivery. For this lookup only, supply the requested destination of B on both sides. Swap just the first decisions across the two deliveries. The count of actions stays at 328 waits, 310 retries and two invalid. Strict completions fall from 422 to 331 out of 640: 97 losses and six gains. The text rule cannot change under this exchange.

| Endpoint | Text rule with B | Original choices with B | Exchanged choices with B | Gain / loss on exchange | Pairs passing both before → after |
|---|---:|---:|---:|---:|---:|
| Strict | 384 | 422 | 331 | 6 / 97 | 111 → 68 |
| Low impact | 381 | 419 | 328 | 6 / 97 | 111 → 68 |
| Transport witnessed | 310 | 302 | 205 | 6 / 103 | 46 → 3 |

All values above use the 319 physical branches, **not new policy runs**. Switching from the observed second route to the supplied one changes no endpoint labels here, even though not every route was correct. The comparison from the text rule to 8B's first choices gains 48 and loses ten strict finishes, yet gains 53 and loses 61 transport witnesses. This is not an end-to-end model ranking. Correct assignment helps compared with reversing it, but more terminal success need not mean more verified transport.

| Surface | Strict before → after | Gain / loss | Must switch: aligned / reversed / same / invalid | Witnessed before → after |
|---|---:|---:|---:|---:|
| Main | 118 → 94 | 2 / 26 | 9 / 0 / 5 / 1 | 85 → 59 |
| Kitchen | 122 → 91 | 0 / 31 | 14 / 0 / 4 / 0 | 89 → 57 |
| Living | 77 → 67 | 2 / 12 | 4 / 1 / 5 / 0 | 51 → 39 |
| Study | 105 → 79 | 2 / 28 | 12 / 1 / 1 / 0 | 77 → 50 |
| All | 422 → 331 | 6 / 97 | 39 / 2 / 15 / 1 | 302 → 205 |

For transport-witnessed opportunities the corresponding orientation counts are 45 / 2 / 79 / 1 on 127 pairs, not the 57 strict opportunities. These two sets cover 30 and ten ordered object pairs respectively. The comparison is conditional on measured branches and one policy. It does not show that the model would respond the same way to an altered image, explain a mechanism, or establish OOD.

```sh
D=experiments/shared/codex-332-rua-tabletop-transfer
E=experiments/shared/codex-361-rua-return-exchange
python -B -I -S "$E/exchange361.py" --index "$D/index-8b.json" \
  --seal 9d06cd8b2537820e9537657a98b80856ff68925544a31c2d5c625f0c1ce5e309 \
  --report "$D/report-8b.json" --report-pin 192ebe31dd9246671ab3f07bf6e99adb84945b110761a3f3da92b89d8d72ea95 \
  --verify "$E/exchange-8b.json"
```

This also rechecks the 40 original transfer blocks, full primary and text rule. 3.14 and 3.10 agree on `4bb6518bbbf09d7e49f5e9e3ecddd4039b3d92723be371686b5899d6daaff01d`.
