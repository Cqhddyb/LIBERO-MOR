# What did the fingers do during a real policy rollout?

[Registration](../2026-12-28-codex-215-atlas-policy-contact.md) · [Paired roster](plan.json) · [Geometry definition](../codex-214-rua-contact-geometry/README.md) · [Public motion reader](../../../scripts/vla_diag_contact_motion.py)

## Run a target-contact card on your own policy

Python 3.10+, standard library. Start with an artificial example in a scratch directory:

```sh
V=scripts/vla_diag_contact_motion.py
python -I -S "$V" --example > example-motion.json
python -I -S "$V" --score example-motion.json
```

The input is one target over one full episode. It needs neither a hand-back nor a success label. For the example expect `stage: O_no_F`, `bilateral_lift: true`, `facing_lift: false`. The opposing surfaces in the synthetic trace do not face each other across all of the point pairs. This checks the scorer, not a model.

1. Bind the instruction, reset, target, horizon and collision geoms **before** the episode. Track the requested object, not whichever one was touched first. Use the [evaluator-side reader](../codex-214-rua-contact-geometry/README.md#inspect-your-own-hand-back) once per physical control tick with `direction=None`. Never send the resulting data to the model. Record the object's change in height from the settled reset, not the tool's height.
2. Write `{"schema":"atlas-target-contact-v1","geometry":"atlas-finger-directions-v1","horizon":280,"samples":[...]}` with each entry `[tick, row]` in order starting at 1, including **empty-contact samples**. Use the actual frozen horizon. Missing observations are not empty contacts. If a task has several goals, keep their target records separate. Do not add a hand-back at a made-up time.
3. Run `--score` or import `score(packet)` from `scripts.vla_diag_contact_motion`. Report the result *beside* the independent episode verdict. A signed receipt outside this tool must bind the packet to a real trajectory. The tool checks sample continuity but cannot authenticate a supplied target, frame or horizon.

| Evidence | Requires three consecutive control samples of … |
|---|---|
| B | Both fingers touching the requested object. The `grips` field reproduces the conventional contact signal; a new run requires three off samples first. |
| O | B, with every left/right normal pair opposed. |
| F | O, with every pair separated by ≥1 mm and facing inward. |
| L | F while the target body origin is ≥30 mm above its reference. |

`no_B`, `B_no_O`, `O_no_F`, `F_no_L` and `L` partition episodes by the strongest **observed signal**, not skill or failure severity. `first3` records confirmation ticks or `null`. `bilateral_lift` requires height and B at the same three samples **without** the normal test. `raised_without_facing_lift` means this signal occurred but L never did. It does not say which contact caused the rise or that there was no grip. Do not replace the success judge with this ladder.

## Source panel

All four single-object instructions on 40 selected low workspaces from [MolmoAct2](../codex-190-atlas-low-policy-panel/README.md) and [TBD-VLA](../codex-191-atlas-low-second-policy/README.md). The two policies share 160 requests, not the subsequent motions. These are 320 **existing** recordings, not additional distinct tasks, training examples or RUA calls. Each matched request compares the same scene, both initial views, target and assigned destination. The six target classes differ from the two calibration objects. This does not imply training-set novelty. The research question is post hoc with respect to previously published outcomes.

## What would a mandatory inward-lift gate reject?

**20 of the 34 original strict completions** had B with a concurrent rise but never L. They cover 18 requests on 12 starts: 12 bowl, 6 red mug and 2 porcelain mug motions. Conversely, 43 of 57 motions with L did not end in strict completion (40 requests, 23 starts). This is disagreement between two *different observations*, not a measured grip detection error rate. A controller can lift and still fail to place or release. Neither a hand-back, two fingers nor the stronger geometry alone verifies task completion.

| Policy, 160 requests each | B | O | F | L | B with rise | B with rise, never L | Strict / tolerant | Strict but no L | Lost by end | Regrasp signal |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| MolmoAct2 | 67 | 59 | 34 | 32 | 62 | 30 | 19 / 19 | 12 | 2 | 14 |
| TBD-VLA | 61 | 58 | 27 | 25 | 57 | 32 | 15 / 15 | 8 | 7 | 21 |

The five exclusive counts (`no_B` through `L`) are **93/8/25/2/32** and **99/3/31/2/25**. Of 160 paired requests only 8 exhibited L on both policies; 24 on MolmoAct2 alone, 17 on TBD-VLA alone and 111 on neither. Only three had strict completion on both. Strict and tolerant totals happen to tie, but two TBD-VLA motions change membership. Do not treat one criterion as a superset of the other.

| Stratum (per policy) | n | MolmoAct2 B/O/F/L | TBD-VLA B/O/F/L | Strict without L, MolmoAct2 / TBD-VLA |
|---|---:|---|---|---|
| Black bowl | 16 | 16/16/0/0 | 4/4/0/0 | 10 / 2 |
| Alphabet soup | 24 | 19/17/17/17 | 12/12/12/12 | 0 / 0 |
| Macaroni and cheese | 24 | 2/0/0/0 | 0/0/0/0 | 0 / 0 |
| Milk | 16 | 3/3/3/3 | 8/7/7/7 | 0 / 0 |
| Porcelain mug | 40 | 6/5/3/3 | 13/12/0/0 | 0 / 2 |
| Red coffee mug | 40 | 21/18/11/9 | 24/23/8/6 | 2 / 4 |
| Coffee table, all targets | 80 | 25/22/12/11 | 25/23/4/4 | 4 / 4 |
| Floor, all targets | 80 | 42/37/22/21 | 36/35/23/21 | 8 / 4 |

The last two rows regroup the same requests. Object geometry, policy, pose and destination are not independently randomized. No claim about architecture, training coverage or shape as the cause.

```sh
D=experiments/shared/codex-215-atlas-policy-contact
python "$D/card215.py"
python -m unittest discover -s "$D"
```

The [pilot](pilot.json.gz) is included once alongside the [remaining 312 records](rest.json.gz). The public recount checks all reduced histories and the original task labels, including joint outcomes per stage. Full card SHA-256: `7b18007630ccac18daee374aaddca135983f195d12e4a40f1a66a0c604f1a93f`. Independent CPU playback and a separate check starting from raw contacts verified 89,600 ticks, 70,916 finger-target contact points and 102,214 cross-finger pairs. Those are integrity checks, **not** sample sizes. Raw tapes and point coordinates are not in the public recount.
