# How far does an instruction-only retry rule transfer?

[Registration](../2026-12-31-codex-324-rua-text-baseline.md) · [Text-only code](../../../scripts/vla_diag_rua_text_baseline.py) · [Frozen rule](policy.json) · [Input and decision commitment](commitment.json) · [All decisions](decisions.json.gz) · [Source reconstruction](freeze324.py)

**No target outcomes were used for this release.** The earlier [information limit](../codex-323-rua-decision-limits/README.md) chose an action per instruction in hindsight. This negative control commits to a single rule on the exchanged layouts *before* reading the new four-table continuations. This is a layout change within the same four surface families, not four previously unseen rooms or a test of a model's training data.

For each of 84 source instructions, compare the strict counts of waiting and retrying A while sending B to the container explicitly named at the end of the instruction. Retry only on a strict advantage. Of 84 strings, 21 favor retry, 41 tie and the other 22 favor waiting. The policy contains only the 21 strings. It always waits on ties or unknown strings. The same decisions apply to every endpoint; no score-specific tuning. This controlled grammar is not open-ended language understanding.

Target: the remaining 160 resets on [the four tables](../codex-318-rua-tabletop-frames/README.md), two deliveries and two instructions each. Of 88 strings, 84 are seen in the source (612/640 positions), 4 are not (28/640). All 320 same-instruction pairs receive identical decisions. The rule waits in 486 positions and retries in 154. It routes B to each bin 320 times. No source and target reset, prefix, hand-back state or ordered image pair digest coincides. Shared words and object identities are intentional. Neither position selection nor the action depends on target success. The four pilot resets are excluded from this comparison.

```sh
D=experiments/shared/codex-324-rua-text-baseline
python -B -I -S "$D/freeze324.py" verify
python -B -I -S -m unittest discover -s "$D"
python -B -I -S scripts/vla_diag_rua_text_baseline.py --policy "$D/policy.json" \
  --instruction 'put the alphabet soup in the basket and the butter in the wooden tray'
```

The last command takes one user instruction, no image or ID, and returns `retry` then `tray`. The organizer—not the rule—binds each action to the corresponding physical arm. No model, paid API, simulator or checkpoint is needed to reproduce the commitment.
