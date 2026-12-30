# Does motion precision matter more after the first or second hand-back?

[Registration](../2026-12-31-codex-325-rua-block-fidelity.md) · [Original pilot](../codex-319-rua-tabletop-controls/README.md) · [Factorial counter and adapter](../../../scripts/vla_diag_rua_block_fidelity.py) · [Private-tape host](host325.py) · [Offline reader](audit325.py)

## The same decisions can face a different recovery test

[Committed transmissions](plan.json.gz) · [128 new physical records](receipts.json.gz) · [All paired switches, gains and losses](card.json) · [Portable verification](verify325.py)

The original 32 pilot paths use four tables but just one object pair. Of 192 intervention assignments, 32 were identical to an original and 32 reused another intervention. The remaining 128 distinct streams ran once each, plus a separate replay of all 107,520 ticks. No policy was called.

Here the control waits when A is confirmed correct, retries when wrong and targets B as requested. There are 16 positions. A required switch is a property of **all available branches**, not of the control's chosen trajectory. It counts pairs with the same instruction and different initial deliveries where only waiting on the correct start and retrying on the wrong one can pass both.

| Levels per motion axis | Changed blocks | Strict / 16 | Gain / loss vs original | Transport witnessed / 16 | Strict switch required / 8 |
|---|---|---:|---:|---:|---:|
| Original | None | 14 | — | 12 | 6 |
| 255 | A only | 14 | 1 / 1 | 11 | 6 |
| 255 | B only | 13 | 0 / 1 | 12 | 3 |
| 255 | A and B | 12 | 0 / 2 | 11 | 3 |
| 15 | A only | 13 | 0 / 1 | 12 | 3 |
| 15 | B only | 12 | 2 / 4 | 9 | 4 |
| 15 | A and B | 10 | 0 / 4 | 10 | 1 |

Low-impact counts match the strict ones here. When rounding both blocks to 15 levels, two originally correct starts and two originally wrong starts lost strict completion. Changing only B led to **two gains and four losses**. The effects of changing A and B in isolation do not add up to the joint effect. Recompute the physical reference and the switch opportunities whenever the motion interface changes. This small pilot does not estimate the effect on a different skill, a replanning agent or the other 160 resets.

```sh
python -B -I -S experiments/shared/codex-325-rua-block-fidelity/verify325.py
```

The sealed host used Python 3.10. A native 3.14 recount differed in three sums of squared transmission errors, not in any count, event, dispatch or outcome. The portable reader first verifies the unchanged plan, receipts and original card. It checks the local native sums and adds the 32 block errors in the original order, one addition at a time. The complete card must match the original digest, with no tolerance or discarded field. Use this reader rather than `audit325.py verify` across Python versions.

## What changes

Keep the first 280 commands, then transmit A (wait or retry, 281–560) and B (second delivery, 561–840) with or without rounding. Each setting has its own four-bit comparison in order **00, 10, 01, 11**, where `1` means rounded. Use 255 or 15 equally spaced motion levels, with exact gripper commands. Compare to the same original float32 stream, never to a newly planned action after the states diverge. The simulator's low-level controller still reacts. This is not a whole-body benchmark or a claim about an online planner.

One measured start can have two user intentions. Read B at the requested destination and compare choices for A. The primary diagnostic uses the independent initial placement label to select wait when correct and retry when wrong. It is a **control**, not a participant. Compare fixed wait and fixed retry too. An effect is the count gained minus the count lost relative to the same paired start. An interaction is `11 - 01 - 10 + 00` summed over starts. A net zero can hide changed outcomes. Two pair axes reuse the same positions.

## Check the tooling

```sh
D=experiments/shared/codex-325-rua-block-fidelity
python -B -I -S -m unittest discover -s "$D" -p 'test_audit*.py'
python -B -I -m unittest discover -s "$D" -p 'test_host*.py'  # requires NumPy
```

For a trusted organizer, `host325.py plan --source "$FRAMES" --bank "$CONTROLS"` expects the original 318 and 319 private trial directories for the pilot. It checks source records and maps identical complete streams to one execution before running anything. Register the plan digest externally before `host325.py run --source "$FRAMES" --bank "$CONTROLS" --permit "$DIGEST" --out "$NEW"` under the unchanged CPU-only physics profile. Never replace a spent job. Neither the original command arrays nor the applied ones should be exported. Public recounting is not independent authentication of a private tape.
