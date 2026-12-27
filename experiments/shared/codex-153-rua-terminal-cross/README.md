# Would the observer notice if the robot moved the wrong package?

[Registration](../2026-12-28-codex-153-rua-terminal-cross.md) · [Frozen inputs](freeze.json) · [2B pilot](pilot-2b.json) · [8B pilot](pilot-8b.json) · [Remaining model receipts](remaining.json.gz) · [Card](card.json) · [External CLI](../../../scripts/vla_diag_rua_terminal.py)

**The 8B observer and a rule that always says `FAILED` both got 208/256
questions right.** The observer identified 27 genuine successes but also
made 27 false positive declarations. It distinguished the two destinations
more often than the two packages. Raw accuracy hides both differences.

## What changes in each comparison?

Reuse the [80 independently replayed paths](../codex-135-rua-physical-action-tree/README.md).
At each terminal front/wrist image pair ask four separate questions: is the
pudding on the plate, the pudding in the basket, the cream cheese on the
plate, or the cream cheese in the basket? All questions also require release.
Every reference label agrees across final support, the simulator predicate,
windowed strict and tolerant success. A single image does **not** let an
observer independently verify ten consecutive ticks. The observer never
receives the route, prior actions, aperture, intervention or physical result.

Each Qwen3-VL observer handled 320 image questions plus four uniform-gray
controls once each. Both used CPU BF16, eight threads, greedy SDPA and a
12-token cap. We checked the packet bytes against the reconstructed bank,
then matched host replies to separately written model receipts. We made
648 new model calls and **zero** new robot trials. This is not autonomous
routing, an agent reporting on its own actions, or a real-time benchmark.
The 2B and 8B runtimes differ; these observations are not a parameter-count
effect. The first layout is development only. The four transfer layouts are
related variants of one graph, not 256 independent tasks.

## Transfer: 64 terminal views × four questions

In 48 views one claim was true; in 16 views none was true. Balanced accuracy
is the mean of true-positive and true-negative rates. Invalid words score as
neither a correct positive nor a correct negative. Both models gave only
legal replies here.

| Observer | Correct / 256 | True DONE / 48 | False DONE / 208 | Balanced accuracy | All four right on positive views / 48 | Reject all on negative views / 16 |
|---|---:|---:|---:|---:|---:|---:|
| Always FAILED | 208 | 0 | 0 | 50.00% | 0 | 16 |
| Always DONE | 48 | 48 | 208 | 50.00% | 0 | 0 |
| 2B, RGB | 48 | 48 | 208 | 50.00% | 0 | 0 |
| 8B, gray | 168 | 12 | 52 | 50.00% | 12 | 0 |
| 8B, RGB | 208 | 27 | 27 | 71.63% | 6 | 14 |

**The positive-view test alone is also insufficient.** On gray inputs the
8B model accepted only pudding on the plate. Reusing its four answers across
all views gets 12/48 positive views entirely right by coincidence, but it
cannot pass a fixed-text pair when the true answer changes. With RGB instead
of gray, the 8B model changed 70 answers: 55 gains and 15 losses. Of the 54
RGB `DONE` answers, 27 were wrong. The 2B model said `DONE` on all 324 inputs.

### Both sides correct when the physical truth changes

| Change one axis | 2B RGB | 8B gray | 8B RGB |
|---|---:|---:|---:|
| Same images, change requested package | 0/48 | 12/48 | 6/48 |
| Same images, change requested destination | 0/48 | 12/48 | 27/48 |
| Same question, change actual package | 0/48 | 0/48 | 6/48 |
| Same question, change actual destination | 0/48 | 0/48 | 27/48 |

For the last two rows we hold the layout, intervention, final control choice
and other route axis fixed. Different physical routes can change many pixels;
this is not an isolated object edit. The rows share inputs and are not four
replications. On the first row 8B accepted both packages in 21 pairs and
rejected both in 18. This diagnoses a failure to separate those claims here,
not its internal cause. On development, 2B and 8B answered 12/64 and 54/64
correctly and passed 0/12 and 2/12 positive views, respectively.

## Recount or bring another observer

From the repository root with Python 3.10+, NumPy and Pillow:

```sh
D=experiments/shared/codex-153-rua-terminal-cross
CLI=scripts/vla_diag_rua_terminal.py
python "$D/card153.py"
python -m unittest discover -s "$D"
python "$CLI" self-check
```

These commands check published records and score the fixed controls. To
check actual packet bytes or test a worker, privately [rebuild the two-view
archive](../codex-139-rua-clean-rebuild/README.md) and set `ZIP` to its path.
Use fresh output names. The example is intentionally an always-FAILED rule:

```sh
python "$D/card153.py" --archive "$ZIP"
python "$CLI" run "$ZIP" result --worker python -I -u "$D/example153.py"
python "$CLI" verify "$ZIP" result
python "$CLI" score result/answers.json independent.json
```

Replace `decide()` in [the example](example153.py) with a deterministic
stateless observer. Follow the [two-field JSONL protocol](../codex-136-rua-interactive-tree/README.md).
Only `text` and front-then-wrist RGB cross the boundary. Respond with the
question hash and `DONE` or `FAILED`. A short out-of-menu answer is `INVALID`;
missing replies stop evaluation. Never resume a pending question. Use trusted
argv or a separate sandbox; `-I` is not a security boundary. Keep archive,
labels, time and other calls inaccessible to the worker. The independent
`score` requires all 324 distinct keys and checks no runtime or model identity.
`verify` additionally checks request bytes, receipts, and the complete file set.

The [audited dispatcher](exam153.py) additionally checks model-side output
logs, two synthetic consistency probes and checkpoint identities. Use the
[2B](../codex-137-rua-tree-real-worker/infer137.py) or [8B](infer153.py)
worker and a separate private sidecar directory for each of `pilot` and
`rest`. The eight-question pilot must be sealed and its own local digest
approved before the remaining 316. Host waits include process startup on
the first question. Do not add model time to those waits. Never substitute
observer decisions for the independently measured physical result.
