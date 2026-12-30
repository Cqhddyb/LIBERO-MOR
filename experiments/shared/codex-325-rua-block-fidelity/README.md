# Does motion precision matter more after the first or second hand-back?

[Registration](../2026-12-31-codex-325-rua-block-fidelity.md) · [Original pilot](../codex-319-rua-tabletop-controls/README.md) · [Factorial counter and adapter](../../../scripts/vla_diag_rua_block_fidelity.py) · [Private-tape host](host325.py) · [Offline reader](audit325.py)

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
