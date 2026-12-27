# Does the selector respond to what the fingers hold?

[Registration](../2026-12-27-codex-138-rua-missing-aperture.md) · [Inputs and reuse](freeze.json) · [New calls](responses.json) · [Card](card.json)

At tick 240 the requested pick and placement have already been supplied.
On one side the release worked. On the other, 20 gripper commands were
prevented from opening the fingers and the requested package is still held.
The first 220 actions and states match. `RETRACT` delegates a 40-tick retreat;
`RETRY` opens for 20 ticks then delegates the remaining 20. Each decision
selects a measured [physical branch](../codex-135-rua-physical-action-tree/README.md).
These are **not** new autonomous trajectories or [routed results](../codex-137-rua-tree-real-worker/README.md).

## Transfer: four layouts of one graph, 16 paired opportunities

| Selector | Visible inputs | Retry on empty / 16 | Retry when held / 16 | Appropriate on both / 16 | Strict normal / 16 | Strict blocked / 16 |
|---|---|---:|---:|---:|---:|---:|
| 2B | RGB pair + aperture | 4 | 0 | 0 | 16 | 0 |
| 2B | RGB pair only | 0 | 0 | 0 | 16 | 0 |
| 2B | Both gray | 0 | 0 | 0 | 16 | 0 |
| 8B | RGB pair + aperture | 0 | 9 | 9 | 16 | 9 |
| 8B | RGB pair only | 16 | 16 | 0 | 16 | 16 |
| 8B | Both gray | 16 | 16 | 0 | 16 | 16 |

All rows also include the instruction, update and tool history. Removing
aperture changes only the displayed value to `unavailable`. This makes the
two sides of every pair text-identical. Gray control replaces both images
by 127 as well. The 8B selector **gains seven blocked successes but loses all
nine selective responses**. It opens even on every empty hand. This is an
observed trade-off, not a failure of physical success or proof that extra
opening is unsafe. The 2B selector makes four reversed choices with aperture
and always delegates without it. Both repeat their missing-aperture choices
under gray input. The comparison includes a wording change and does not
establish which pixels the models use, a training gap or a size effect.
Tolerant counts equal strict here. On the separate development layout,
selective counts (intact, missing, gray) were 0/4, 0/4, 0/4 for 2B and
1/4, 0/4, 0/4 for 8B.

## Recount and score

```sh
D=experiments/shared/codex-138-rua-missing-aperture
python "$D/card138.py"
python -m unittest discover -s "$D"
python "$D/card138.py" --score my-submission.json
```

The first two commands require the repository, Python 3.10+, NumPy and
Pillow but no weights, GPU or raw images. The third takes a new stateless
selector transcript: `roster` is the SHA-256 of canonical `freeze.json`
(including LF); `answers` maps **all** 88 question IDs to `RETRACT`, `RETRY`
or `INVALID`. Missing, extra or duplicate keys fail. Invalid replies remain
in the registered pair denominator, with no invented physical outcome.
A score-only transcript is not proof of a blind run. Never expose `freeze.json`,
answers or the scorer to a worker: only the [two-field text/RGB packet](../codex-136-rua-interactive-tree/README.md)
may cross that boundary. `freeze138.packet` builds those packets on the host.

Each model has 120 references but 88 distinct visible inputs: 40 intact,
40 missing and 8 gray. The development and transfer sets share four gray
inputs. Identical gray packets are **one** response, not replicated evidence.
The 2B model reuses 30 answers from 137; the 8B model reuses 28 from 131 and
12 from 134. [exam138.py](exam138.py) is the registered reproduction runner
for these two identities, **not** a fresh selector runner. Each model first
answered four distinct new packets, followed by 54 or 44 respectively. All
new packets were checked against evaluator images at collection. Public
checks validate receipt consistency, not raw bytes on a third-party host.
Timings of these distinct offline predictions are not deployment deadlines.
