# From four resets to 44 object pairs: register the questions first

[Experiment log](../2026-12-31-codex-332-rua-tabletop-transfer.md) · [Input-only roster](roster332.py) · [Block identities](blocks.json) · [Offline eligibility check](check332.py) · [Separate single-pair pilots](../codex-330-rua-tabletop-paired-peers/README.md)

This is a public development transfer panel. **A roster is not a score.** No position from the four-reset pilot contributes. The roster reuses the [recorded first observations](../codex-318-rua-tabletop-frames/README.md), [physical alternatives](../codex-319-rua-tabletop-controls/README.md) and [previously committed input order](../codex-324-rua-text-baseline/README.md). It is not a training-exclusion claim.

| Unit | Count | Interpretation |
|---|---:|---|
| Ordered object pairs | 44 | Distinct from the one pilot pair; individual objects may recur |
| Resets | 160 | Main 44, kitchen 44, living 33, study 39; not separate rooms |
| First hand-backs | 320 | Two distinct deliveries per reset, tick 280 |
| Positions per participant | 640 | Two instructions per hand-back. All four unconfirmed positions count toward completion |
| Full blocks per participant | 40 | Four whole resets per block; 16 consecutive positions, not a new pilot |

The same instruction under opposite deliveries yields 320 pairs. With B's requested destination fixed, the measured paths require switching between wait and retry on 57 for strict completion (127 with transport evidence). For the same observations under opposed goals, the corresponding counts are 127 and 126. These are physical opportunities, **not** successful decisions. The outcome reader must stay off the participant host. Excluded scene slots remain absent; ordinal indices are not scene IDs.

```sh
D=experiments/shared/codex-332-rua-tabletop-transfer
python -B -I -S "$D/check332.py"
python -B -I -S -m unittest discover -s "$D"
```

The first command rechecks all 1,280 physical controls against the frozen order without starting a model or simulator. The schedule digest is `42287fa1250b987250883b7bccf57c1f13fd36dc162fc9e18d9b5eed44e49026`. The ordered host-question digest is `9cf681cac4856e0d892fe7d202cd275fb61c318c2a94953f94ac3e63bb644b07`. Neither the host questions nor the offline controls may be sent as metadata to the participant. Only protocol text and two authorized RGB views are allowed.
