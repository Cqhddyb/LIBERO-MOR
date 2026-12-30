# Which camera change saves time at a hand-back?

[Registration](../2026-12-30-codex-303-rua-camera-cost.md) · [Host component](../../../scripts/vla_diag_rua_render_session.py) · [Measurements](measurements.json) · [Paired estimates](card.json)

**Keep the renderer across hand-backs, not the pixels.** On these software-rendered paths, keeping the renderer for one reset saved 29.54% of total replay time **while still producing two fresh pairs at each decision**. Also sharing pixels saved a further 1.98% relative to that configuration, and two paths became slower. A cache hit cannot serve as a second independent image witness.

| One reset, one tape | Pair productions / renderer creations / hits across 16 | Median camera (s) | Median replay (s) | Sum of replay times (s) | Reduction vs per-read, ratio of sums |
|---|---:|---:|---:|---:|---:|
| New renderer per production, two productions | 64 / 64 / 0 | 11.656 | 26.856 | 428.985 | — |
| New renderer, share only the current pair | 32 / 32 / 32 | 5.772 | 21.200 | 337.021 | 21.44% |
| Keep renderer, two productions | 64 / 16 / 0 | 3.567 | 18.863 | 302.248 | 29.54% |
| Keep renderer, share only the current pair | 32 / 16 / 32 | 3.193 | 18.753 | 296.265 | 30.94% |

**Matched observations.** All 16 [development tapes](../codex-300-rua-live-split/README.md) ran faster than per-read in each alternative. Keeping the renderer without sharing pixels saved a median **7.938 s** per matched replay. Adding pixel sharing to that saved a median **0.399 s** (14 faster, 2 slower); the camera portion fell on 15 and rose on 1. For both changes versus per-read, the median matched saving was 8.413 s. Aggregate differences are not differences of medians. When every read creates a renderer, sharing pixels avoids a creation as well as a render; do not add the two percentage reductions.

**Controls.** Each of four development resets contributes two instructions and two first dispatches. Every path ran on a fresh reset in each condition. Four single-threaded software simulation processes ran in parallel, keeping all four measurements for a tape on one process. The orders `0132`, `1203`, `2310`, `3021` occurred four times each, balancing position and ordered neighbors. Every replay reproduced the original action, control, state, two image packets (ticks 280 and 560) and physical verdict commitments. Total: 64 replays, 53,760 control ticks and 128 checked camera boundaries. No model calls, new scores, changes to the online protocol or timeout measurements. These are costs of this replay stack, not estimates for a GPU renderer, online throughput, task success or real-time deployment.

The camera clock covers reads, checks and final session close. Replay also includes physics and adjudication, not environment reset or initial file loading. Summed durations are **not** elapsed batch time across processes. Never move a camera charge into an agent's inference timer or silently change one participant's camera policy. The independent replay remains necessary even with matched reads.

From this directory, two standard-library readers check the anonymized receipts and the source development commitments. The second does not import the first. They do not execute physics or require access to the private tapes.

```sh
python -B -I -S audit303.py verify
python -B -I -S recount303.py
```

Both must produce `2bfc171d8959059c57b0a24a6f2696caacc4600849582e0b913b15f826e86e18` (canonical JSON SHA-256).
