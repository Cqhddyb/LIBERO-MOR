# Does the policy see the action at the decision where it will need it?

[Preregistration](../2026-12-29-codex-255-execution-aligned-rotation.md) · [Design](design.json) · [Prior training](../codex-152-target-rotation/README.md)

**A label is not the same as a decision.** The earlier policy saw both switch
commands in the loss on every demonstration. But in only 8 of 80 demonstrations
per adaptation did the optimizer sample **both** observations at the times the
controller would actually query them. This is a property of supervised chunks,
not proof that sampling caused a missed grasp. The learner may visit entirely
different states in a rollout.

Each of the three arms uses 80 demonstrations. Their *times* match by design;
the demonstrations overlap (120 unique, 60 starts). Do not multiply the counts
below by three to estimate independent evidence. All indices are zero-based.

| Per arm | Recorded training (152) | Proposed calibration |
|---|---:|---:|
| Distinct sampled observation positions | 4,800 | 4,800 |
| Observation matches scheduled decision | 504/1,920 | 1,920/1,920 |
| Commands covered from that decision | 4,940/18,800 | 18,800/18,800 |
| Exact observation for closing at 65 (query 60) | 12/80 | 80/80 |
| Exact observation for releasing at 187 (query 180) | 12/80 | 80/80 |
| Both exact observations | 8/80 | 80/80 |
| Both commands appear as labels in some supervised chunk | 80/80 | 80/80 |
| Supervised time slots, including overlapping chunks, excluding padding | 212,812 | 46,948 |

A 235-tick rollout executes ten commands per query except five on the last
query. A training chunk is 50 ticks. The proposed calibration substitutes
1,416 draws and restricts the direct loss to the first ten valid positions
of each chunk. This **joint change** does not isolate either intervention.
It does not remove the remainder of the noisy chunk from the model input.
No execution score is implied, and no claim about pretraining exposure follows.

## Check and reuse

```sh
D=experiments/shared/codex-255-execution-aligned-rotation
python -I -S "$D/independent255.py"  # stdlib; no model or simulator
python "$D/design255.py" --export new-rosters  # main reader needs NumPy
python scripts/vla_diag_execution_coverage.py new-rosters/observed0.json --pin 80b2af03e18d2a88421438c2bc587089d3f4c2ad780b3e55d2009ad936260738
python -m unittest discover -s "$D"
```

For a new model, use an independently committed list of objects like
`{"id":"demo1","length":235,"execute":10,"chunk":50,"supervised":50,"offsets":[0,60,180],"events":{"close":65,"release":187}}`.
`offsets` is in draw order, without replacement. The pin is SHA-256 of compact
sorted-key JSON (`ensure_ascii=True`, no trailing newline). The tool assumes
fixed execution stride and an episode starting with a query. It rejects
missing event names, repeated demonstration IDs and invalid offsets. Separate
`prefix_other` (a different context would execute the label) from `distant`
(label beyond the executed prefix). These are occurrence counts, not trials.
The reader verifies the public command commitment; only the private source
check [actions255.py](actions255.py) actually reads the 120 original arrays.
