# Which image is valid at a physical hand-back?

[Registration](../2026-12-30-codex-318-rua-tabletop-frames.md) · [Physical windows](../codex-317-rua-tabletop-handback/README.md) · [Host](run318.py) · [Public checks](../../../scripts/vla_diag_rua_tabletop_frames.py) · [Pilot receipts](pilot.json.gz) · [Pilot counts](pilot-card.json)

## Pilot: four resets, both first deliveries

All eight reconstructed 560-tick tapes matched their original 267 command, state and event histories. A separate pass replayed the same continuous actions with the cameras enabled at three post-step ticks. All 24 dual-view samples were bit-identical when read again without a step. Physical state before, between and after the reads agreed with the corresponding step in the original history. No policy was queried. The panel is not a measure of latency, deadline success, or the benefit of caching.

| Compared with tick 280 | Same physical location label / 8 | Identical dual view / 8 | Front pixels changed / 524,288 | Wrist pixels changed / 524,288 |
|---|---:|---:|---:|---:|
| Tick 260, 1 s earlier | 8 | 0 | 11,229 (2.14%) | 102,358 (19.52%) |
| Tick 220, 3 s earlier | 0 | 0 | 83,740 (15.97%) | 483,657 (92.25%) |

Each count pools eight 256 × 256 images per camera. Any changed color channel counts, even a one-level difference. All four opposite-delivery pairs differed in each camera at each time. An unchanged coarse bin label is not permission to substitute an old observation. Different bytes alone do not establish a meaningful difference to an agent. Use the session, exact post-step tick, camera settings and observation permissions to scope any reuse; account for elapsed time separately.

```sh
python -B -I -S experiments/shared/codex-318-rua-tabletop-frames/read318.py pilot
```

The standard-library reader binds the 317 index and original 267 records and checks the matched directions, times, state and RGB identities, arithmetic bounds and counts. Rechecking pixels, tapes and the full list of 560 state digests requires the private host records. A replay is not an additional participant episode. No results for the other 320 directions are inferred from this pilot.
