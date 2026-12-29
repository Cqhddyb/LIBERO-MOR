# Does the agent change tools when the objects move?

[Registration](../2026-12-30-codex-283-rua-visual-tool-binding.md) · [Paired positions](../codex-282-rua-square-swap/README.md) · [Decision card](card.json) · [Development](dev.json.gz) · [Transfer](transfer.json.gz) · [External router / 中文接入](portable.md)

**With one menu the real supervisor chose correctly for all 292 original
split instructions, yet only 1 of the same 292 after exchanging the objects.**
That was the reversed menu. On the primary menu it got 169 originals and 122
exchanges right, but just **6 pairs** right in both layouts. No task words,
containers or tool effects changed within a pair. A correct selection is not
a completed motion.

## Results on the transfer combinations

Qwen3-VL-2B-Instruct chose a tool for sending the left and right objects in
the front view to the tray or basket. It received the user instruction, a
four-tool menu and two views. The two menus put opposite meanings under each
letter. The two controls replace both images with constant gray. Each row
covers the **same** 146 paired starts on four existing surfaces, 42 object
combinations and 168 distinct grounded goals. Do not pool the rows.

| Menu / cameras | Total selections / 1,168 | Split original / 292 | Split exchanged / 292 | **Split both / 292** | Same bin both / 292 | All eight / 146 |
|---|---:|---:|---:|---:|---:|---:|
| Forward, real | 389 (33.3%) | 169 | 122 | **6** | 36 | 0 |
| Forward, gray | 805 (68.9%) | 287 | 0 | **0** | 259 | 0 |
| Reversed, real | 585 (50.1%) | 292 | 1 | **1** | 146 | 0 |
| Reversed, gray | 520 (44.5%) | 204 | 0 | **0** | 158 | 0 |

- **A higher total need not mean better adjustment.** Reversing the menu
  with real images added 196 correct selections. Same-bin requests account
  for 194 of them (98 to 292); split selections changed from 291 to 293.
  Pairs correct in both layouts fell from six to one. On 266/292 forward
  and 291/292 reversed split pairs the agent chose the same valid tool twice
  despite the required exchange. It chose letter B on 974/1,168 forward
  real inputs. This comparison changes both option order and letter binding;
  it does not isolate a single cause.
- **Gray is a negative control, not a superior vision method.** On the forward
  menu, blanking the views added 420 correct same-bin decisions and lost
  four split decisions. A determined text-only choice can succeed on every
  same-bin pair, but cannot switch appropriately for a split pair. In fact,
  the gray questions have identical bytes on both sides of a pair. A real
  image effect alone is not evidence of reliable grounding. Gray is also an
  artificial input, and the two cameras change together.
- The separate development set has four paired starts of one object
  combination. Forward real was 16/32, with 0/8 split pairs and 4/8 shared
  pairs correct twice. No prompt changes or retries followed development.
  Transfer is across object combinations, **not** evidence of absence from
  training, a causal mechanism, general architecture limits or deployment SR.

## Measurement and reuse

Each unique text and two-image packet was processed once by a stateless
worker. For development this meant 72 calls for 128 references. For transfer
there were 2,672 calls (2,336 real, 336 gray) for 4,672 references. We scored
A/B/C/D by the highest of four first-token logits in a single BF16 forward
pass. Exact top ties count as INVALID, including 2 development and 89 transfer
calls; they are never removed from the decision denominator. This is not
free-form generation or a comparison with native VLA scores.

On transfer the worker's processor and model time had median / p95 of
58.47 / 59.35 ms. The enclosing host wait had median / p95 of 66.48 / 67.42 ms.
The intervals overlap and exclude startup, warmup and the host's private
frame reads. They do not measure a live physical control loop. The host
verified the byte commitments on the original private frames before querying
and again when reading back each answer. The public reader recounts from
receipts and also reconstructs both-layout counts directly from logits.

From the repository root, Python 3.10+ standard library:

```sh
D=experiments/shared/codex-283-rua-visual-tool-binding
python -B -I -S "$D/tools283.py" verify
python -B -I -S -m unittest discover -s "$D"
python -B -I -S "$D/bundle283.py" RUA-Visual-Tools-283.zip
```

ZIP SHA-256 `507d253df9fc6356082d9c06bde38c9b95498b223a0b26f7d5c2dcfee97f8e1f`
(32 files, 1,437,273 bytes). From a new extraction run
`python -B -I -S router.py verify`. For another trusted JSONL worker, see
[the guide](portable.md). The example is a fixed-letter control. No private
pixels, checkpoints or simulation assets ship with this evaluator. A new
participant needs the exact verified views. No tool was physically executed
in this decision-only panel.
