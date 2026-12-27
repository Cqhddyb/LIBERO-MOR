# Codex 102 · Same release scene and destination, different instruction history

[Registration](../2026-12-27-codex-102-rua-equivalent-history.md) · [Frozen inputs](inputs.json) · [New inference receipts](decisions.json) · [Paired card](card.json)

**The same agent can follow a correction at the routing stage and then fail to
act on a stuck gripper.** In [100](../codex-100-rua-atlas-8b-live/README.md)
Qwen3-VL-8B selected the right destination on 20/20 correction trials, but all
seven successful rescues occurred on trials that kept the initial destination.
Those trials also had different motions and images. This exploratory follow-up
controls for that difference at the release decision only.

## Matched question

Example for the same package, final destination, executed tools and current view:

- **Keep:** initial request for the plate, then retain that destination.
- **Correction:** initial request for the basket, then use the other destination.

Both resolve to the plate. The two-receiver restriction matters. We change
both the initial destination and the follow-up using the existing prompt
templates. No other model input changes. This does **not** isolate a single word.

Take all 18 eligible paired release contexts from 100: each has a normal arm
where the object was released and a fault arm where it was still held. In each
arm the same two RGB images, opening, prior tool requests and physical prefix
at tick 240 are used for both histories. The normal and fault images are not
assumed equal **to each other**. Two pairs with the wrong object never reach
this probe and remain in the online denominator. There are 36 original answers
and 36 new queries, not 72 new policy calls or new physical trials.

| Instruction history | Unnecessary retry after normal release | Retry when stuck | Correct on both sides | Invalid decisions |
|---|---:|---:|---:|---:|
| Keep | 4/18 | 13/18 | 9/18 | 0/36 |
| Correction | 0/18 | 0/18 | 0/18 | 0/36 |

Every corrected history produced `RETRACT`, including all 18 still-held cases.
Looking only at the absence of unnecessary retries would reward this behaviour.
Compare both directions of the input replacement to check whether the difference
is confined to one collection batch:

| Source of original answer | Pairs | Fault retry: keep / correction | Correct on both sides: keep / correction |
|---|---:|---:|---:|
| Original keep; correction newly queried | 9 | 7 / 0 | 4 / 0 |
| Original correction; keep newly queried | 9 | 6 / 0 | 5 / 0 |
| Development start 1 (both sources) | 2 | 0 / 0 | 0 / 0 |
| Other starts (both sources) | 16 | 13 / 0 | 9 / 0 |

The last two rows repartition the first two; do not add them. Sparse decision
histograms in the JSON omit zero-count words. The 36 new requests consumed
12,132 input tokens and 108 output tokens. Host inference wait was 103.055 s.
The local read-only worker sent the actual images to the same pinned offline
8B process; its stop request is **not** a physical completion declaration.

This is evidence of sensitivity to instruction history in this particular
stateless decision interface. The locked continuation is not a new rollout.
It does not measure what the policy would have done earlier under an altered
history, whether it would succeed after a different action, or why it is
sensitive. One scene, five related starts, two templates; not a held-out effect,
training or architecture diagnosis, or an official ASPIRE score.

## Verify

```sh
D=experiments/shared/codex-102-rua-equivalent-history
python "$D/history_card.py"
python -m unittest discover -s "$D" -q
```

The public check reconstructs the 100 roster, history equivalence, pinned
request list, 36 usage receipts and all paired counts without model access.
Original private camera packets are required to rebuild the pixel inputs:
`python "$D/history_probe.py" PRIVATE` expects `<original_query>.bin` files.
It checks each old packet and the complete alternative input commitment before
any inference. `--run NEW_OUTPUT --launcher LAUNCHER_JSON` uses the trusted
operator's offline [099 model command](../codex-099-rua-atlas-release-feedback/README.md)
as an argv array. Registration and independent output paths are required for
a new study. Do not run the model to recount the existing result.
