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
