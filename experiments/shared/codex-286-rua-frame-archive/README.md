# When half the camera inputs are stale but the score moves by one

[Registration](../2026-12-30-codex-286-rua-frame-archive.md) · [Delivery records: development](dev.json) / [transfer](transfer.json) · [Effect on recorded choices](card.json)

**Check delivered pixels, not just task scores.** In this controlled fault injection, two different initial placements share a scene name and random seed. With incorrect image reuse and the reversed menu, **584 of 1,168** transfer deliveries contain the wrong image pair, yet only **one** fewer choice is correct. The original [2B evaluation](../codex-283-rua-visual-tool-binding/README.md) did **not** use this broken key.

| Transfer / real views | Wrong pair | Correct | Gains / losses | Split correct on both layouts | Same bin correct on both |
|---|---:|---:|---:|---:|---:|
| Forward, verified | 0 | 389 | — | 6 / 292 | 36 / 292 |
| Forward, original delivered first | 584 | 381 | 18 / 26 | 0 / 292 | 49 / 292 |
| Forward, exchanged delivered first | 584 | 380 | 16 / 25 | 0 / 292 | 49 / 292 |
| Reversed, verified | 0 | 585 | — | 1 / 292 | 146 / 292 |
| Reversed, original delivered first | 584 | 584 | 0 / 1 | 0 / 292 | 146 / 292 |
| Reversed, exchanged delivered first | 584 | 584 | 0 / 1 | 0 / 292 | 146 / 292 |

Each fault runs in isolation. In the two forward orders, 511 of 584 wrong deliveries per order kept the same valid decision, three kept the same invalid decision, and 70 changed it. With reversed aliases the corresponding counts were 565, two and 17. Reusing an answer can **inflate** same-bin consistency because the correct choice does not depend on left/right. It cannot solve a split instruction on both layouts. Identical decisions are not evidence of identical camera inputs.

## Evidence and scope

* The camera host exported 8 development and 292 transfer front/wrist pairs from archived handovers. Each pair has two 256 × 256 × 3 RGB byte arrays. The original reader checked every byte in a separate process. No raw images appear in this release.
* The transfer archive was exercised under two read orders and two cache rules. Four intentions and two aliases use a common view at each physical reset. The reset-bound cache used 292 memory fills for 2,336 references, with zero errors in either order. The intentionally wrong scene-and-seed key used only 146 fills, with 1,168 wrong front views **and** 1,168 wrong wrist views in each order. These are the same 1,168 affected pairs, not independent failures. Fills are not sensor calls or evidence of speedup.
* For each wrong delivery we looked up the previously sealed decision for **exactly that** prompt, menu and pair of RGB byte digests. No new model queries, blank inputs, physical trials, timeouts or measured policy updates. This substitution assumes a stateless worker. Do not apply it to a history-dependent agent. Model scores are choice counts, not robot success.
* Reset and camera profile suffice here only inside a fixed, read-only handover archive. On a live host bind the session, tick, actual render state, calibration and publication permissions as well. Never share the desk of scoring keys with a participant.

## Check a host or supply frames

Python 3.10+, repository root. Only the `pack` adapter needs NumPy. `audit286.py` uses sealed evidence, not direct access to the views.

```sh
D=experiments/shared/codex-286-rua-frame-archive
python -B -I -S "$D/audit286.py"
python -B -I -S -m unittest discover -s "$D"
python -B -I -S "$D/frames286.py" plan dev
python -B -I "$D/frames286.py" pack dev --archive dev.zip --roots original-captures exchanged-captures
python -B -I -S "$D/frames286.py" check dev --archive dev.zip
```

For the last two commands supply **your own** authorized data. Each root has `<source>/private.npz` in the format of the 281/282 handover collector. The adapter reads only `agentview_color` and `robot0_eye_in_hand_color`. The frame plan and both source trees are evaluator-only. For other storage, call `frames.pack(plan['frames'], reader, fresh_path)` in [the archive API](../../../scripts/vla_diag_rua_frame_archive.py) with a trusted callback that returns exactly `(front_bytes, wrist_bytes)`. A failed export may leave a partial file; never consume it without `check`. Use a fresh archive and an isolated process for each split. See the [router protocol](../codex-283-rua-visual-tool-binding/portable.md) for scoring. Neither `plan` nor `check` reconstructs pixels from digests.
