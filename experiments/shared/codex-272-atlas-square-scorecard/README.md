# Same success rate, different coverage: offline destination-square kit

[Registration](../2026-12-29-codex-272-atlas-square-scorecard.md) · [Input format / 中文接入](portable.md) · [Standalone evaluator](../../../scripts/vla_diag_destination_square_audit.py) · [Synthetic controls](synthetic.json) · [Release pins](archive.json)

**Ask for four placements from each reset and report success first.** Next, count the starts where at least one instruction works, where all four work and how often changing one destination preserves the other placement. Do not mistake an incomplete placement for a definite wrong-bin choice.

## Why all four?

The following are **synthetic event logs** on four starts, not model outputs or physical measurements. The first two rows both have 50% strict success. One solves only the two split instructions on every start; the other handles all four assignments at half the starts. A single total cannot distinguish them.

| Wiring check | Strict / 16 | At least one / 4 | All four / 4 | Follow A and preserve B / 8 |
|---|---:|---:|---:|---:|
| Only split assignments | 8 | 4 | 0 | 0 |
| All assignments at the first two starts | 8 | 2 | 2 | 4 |
| Always A to tray, B to basket | 4 | 4 | 0 | 0 |
| Never finish A, always place B correctly | 0 | 0 | 0 | 0 |

In the last row B follows all eight changes, but never preserves a correct A. All eight changes to A are unresolved, not reversed. Only one object changes per comparison; moving it can also affect the difficulty of the other placement. Edges share requests. The scorecard does **not** attribute failures to architecture, training or intent.

## Reproduce the release

From the repository root, choose a new destination. Rebuilding the archive uses the execution-side dependencies. The scorecard, tests and extracted checker use Python 3.10+ standard library alone.

```sh
D=experiments/shared/codex-272-atlas-square-scorecard
python -B -I -S -m unittest discover -s "$D"
python -B -I -S "$D/controls272.py"
python -B -I "$D/bundle272.py" --out Atlas-Destination-Square-272.zip
```

ZIP SHA-256: `4b2d05929f9290f50ed34b569c1c37f50e8b8b11382ab41623311370c85f0fc3` (2,037,608 bytes, 1,213 files). Verify before extraction. From a clean extraction directory run:

```sh
python -B -I -S vla_diag_destination_square_audit.py kit --pin 3d8068232d615e36648b14184a6123173b0fe4217d7232229b933d290410a281
```

The kit contains **604 candidate requests on 151 starts**, covering 172 distinct grounded predicate sets, with BDDL, metadata and a pinned manifest. Only starts with four [CPU geometry witnesses](../codex-270-atlas-destination-square/README.md) qualified. These are not 604 new skills. The archive contains no model, simulator assets or camera approval. Keep evaluator metadata out of the agent's inputs. The [guide](portable.md) describes how to bind your own protocol and complete evaluator logs. A valid file does not independently authenticate observations or authorize an official policy score.

## Check the scorer before selecting starts

All **700 existing** geometry controls on **175** starts entered the endpoint check; 676 passed native strict. For changes to A, local follow / fixed correct / both endpoints strict were 341 / 332 / 327 out of 350; for B, 332 / 341 / 327. Requiring both follow and preservation gave 324 and 325. Unresolved outcomes accounted for 9 and 18 comparisons. These event counts match the independent physical record reader on their common measures. No camera hashes were synthesized for the headless records, no inference was run and no policy score was issued. Do not combine these checks with the synthetic examples or count replay twice.
