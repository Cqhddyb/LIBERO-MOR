# Is the front image from this tick? / 相机缓存何时还能复用？

[登记与复核](../2027-01-02-codex-481-rua-camera-age.md) · [可信宿主守卫](../../../scripts/vla_diag_rua_camera_age.py) · [交还点与实写分支](../codex-476-rua-carry-compensation/README.md) · [新输入](questions.json) · [两种读者](score481.py) / [独立核算](audit481.py)

The same-tick cache is an optimization. Serving a previous tick as the current view is a different intervention. This is a controlled development test of the latter, not evidence that a specific simulator has this bug. The policy was asked about progress, **not** asked to find a cache error.

## Observation contract

An upper controller looks at an object in mid-carry. Did it travel at least 6.5 cm along the requested direction? A second question asks the complement. Insufficient progress selects an eight-tick planar correction. At each of 32 decisions, **both** resulting continuations already have independent executions and replay receipts. There were four starts, four instructions per start and two amounts of lost planar actuation per instruction. The two questions do not double the number of physical decisions.

| As received | Initial front | Current front | Current wrist | Evaluator treatment |
|---|---:|---:|---:|---|
| Fresh | 125 | 146 | 146 | Reuse the 64 sealed answers from 476 |
| Old front | 125 | **125** | 146 | 64 new questions; only the middle image and its commitment change |

Ticks count completed control steps. 21 ticks at 20 Hz are 1.05 s of **simulation**, not inference delay. The trusted host knows the capture event; the model receives only three images and the unchanged text, no age label. For the fault arm we intentionally bypass the guard. The physical outcome is the exact lookup of that decision on the original two alternatives. There is no resimulation, new deployment score, or measurement of how frequently a real cache fails. The sessions were sequential, not a speed comparison. The 350 ms check leaves at least one 50 ms tick from an eight-tick intervention; it never changes the offline grade.

## What changed?

**错拍没有让这个模型掉分，但不能据此证明它对过期画面有鲁棒性。** 对 32 个现场分别问“至少 6.5 cm”或“小于 6.5 cm”。固定问法换图，2B 两组都不改令；固定画面换问法，它在每个现场都改令。对照工具却会因过期画面多选 16 次补偿，丢掉 12 个原能通过的现场，又多通过 4 个。只看名义末窗，所有方法在两个条件下都是 32/32。

| Decision source | Strict, fresh → old | Patch, fresh → old | Correct on both loss levels, fresh → old | Strict losses / gains |
|---|---:|---:|---:|---:|
| Qwen3-VL-2B-Instruct, “at least” | 16/32 → 16/32 | 0 → 0 | 0/16 → 0/16 | 0 / 0 |
| Same model, “less than” | 16/32 → 16/32 | 32 → 32 | 0/16 → 0/16 | 0 / 0 |
| Calibrated front-pair RGB control | 24/32 → 16/32 | 16 → 32 | 8/16 → 0/16 | 12 / 4 |

- The control is a **separate supervised baseline**, not a tool used by the model. The [cross-fit](fit481.py) leaves out one start at a time. From the 24 fresh examples at the other three starts, take the midpoint between class medians of mean absolute RGB change. Compare strictly above the cut for sufficient progress. The cuts for starts 1, 6, 8, 15 were 8031, 7126, 7169, 8031 in thousandths of one pixel-intensity step. This measures image change, not centimeters. Motion of the background, arm and camera can affect it. No training on the stale arm. The 128 lookups used 40 distinct image pairs; raw pixel sums were checked against difference histograms before publication of the [aggregates](readings.json).
- Relative to always continuing, the fresh control rescued 12/16 opportunities but damaged 4/16 otherwise successful continuations. The stale control chose the patch every time, rescuing 16/16 and damaging 16/16. That is not safer. Only one of the four starts passed all eight checks on fresh images and none on old images. Strict and tolerant outcomes agree on this support table. These descriptive counts do not establish visual grounding, architecture, general robustness, or a population effect.
- The trusted stamp check on the registered exposures accepted 32/32 fresh triples and rejected 32/32 stale triples **before any action score**. This is a check of the specified substitution, not a measurement of undetected hardware failures. The two question forms share each triple. Both sessions had 0/64 CPU round trips within 350 ms. Old-front calls took 405.951 s total (median order statistic 6.353 s, P95 6.653 s), vs 434.709 s in the original fresh run. The model always had access to the current wrist view. See [new response commitments](turns.json) and [full results](report.json).

## Use the guard on your own camera stream

Put `scripts/` on the trusted host import path. A host may keep old observations explicitly, but it must not substitute one for a new acquisition. The producer supplies the actual capture identity, not an identity manufactured by the consumer from a request. A single simulation thread owns one cache per reset. `episode` must identify one **execution**, not a reusable scene, task or reset seed. `camera` must distinguish sensor configuration, including any view or rendering mode that changes pixels.

```python
from vla_diag_rua_camera_age import Frame, Stamp, TickCache, require

cache = TickCache(episode)

def capture(camera):
    # Backend returns the acquisition record, not just the last array in its buffer.
    run, view, acquired_tick, rgb = backend.read_stamped(camera)
    return Frame(Stamp(run, view, acquired_tick), rgb.tobytes())

front = cache.get('front', tick, capture)
shared = cache.get('front', tick, capture)  # same object; no second camera read
assert shared is front
require(Stamp(episode, 'front', tick), front.stamp, front.digest, capture_log_digest)
send_to_policy(front.pixels)             # no evaluator tags cross this boundary
```

`require()` checks the content commitment against a separately retained capture log. Equal pixels on consecutive ticks do **not** prove stale acquisition. A provider falsely restamping stale bytes can fool a stamp-only guard. Do not give a guard credit for authenticating its own source. Reject a mismatched acquisition before answering or writing, and record the missing opportunity separately. A simulator step, reset or tick is never purchased by a cache hit.

## Recount and submit

Use a trusted checkout, Python 3.10+ standard library. The following is read-only and never launches a controller or a simulator:

```sh
D=experiments/shared/codex-481-rua-camera-age
python -B -I -S scripts/vla_diag_rua.py example camera-age --text
python -B -I -S "$D/audit481.py" 828ac382ce2746e689ff76035908f011e46a789c04b992d1668139b202153b21
python -B -I -S -m unittest discover -s "$D" -p 'test*481.py'
```

For another controller, a trusted organizer with access to the original RGB packets must collect **all** responses in both arms; the public hashes do not contain the images. Do not submit an existing actor under a new name. The JSON ledger contains exactly `actor` (independently pinned SHA-256 of the submitted controller), `support` (the `physical` digest in `release.json`), `fresh` and `old`. Each arm contains `questions` (its canonical question file digest) and `answers` in the order of that file's `registration` list: [fresh](../codex-476-rua-carry-compensation/questions.json) and [old](questions.json). Use the *different* order for each. Each answer contains exactly `header`, `packet` (the two registered digests), `value` (Boolean), `ns` (generation) and `wait_ns` (round trip including generation). Times are positive integer nanoseconds, generation ≤ round trip < 120 s. No answer is inherited. Obtain `SEAL` separately over the canonical ledger, ASCII JSON with sorted keys, separators `,` and `:`, no NaN or trailing newline. This validates consistency, not the submitter's identity or sensor hardware.

```sh
python -B -I -S scripts/vla_diag_rua.py camera-age-score --ledger ledger.json --actor ACTOR --seal SEAL --text --out checked.json
```

## When is a correct choice impossible from the supplied observation?

[Post-hoc limits](bounds.json) · [Two counters and closed physical evidence](bound481.py). The question is whether the **same input** sometimes requires **opposite actions**. For each group of identical visible inputs, count strict successes of continuing and patching separately. Keep the larger count and sum over groups. This is the best an arbitrary deterministic, memoryless lookup could do **on these exact examples**, knowing all outcomes at table construction. It is not a policy score or a generalization estimate. A group is conflicting if it contains both a continue-only and a patch-only win. A double failure cannot be repaired with better observation; a double success does not require different decisions.

| Input profile | Distinct fresh → old | Conflicting groups, fresh → old | Maximum strict hits, fresh → old |
|---|---:|---:|---:|
| Question and instruction only | 8 → 8 | 8 → 8 | 16 → 16 |
| Text and two front images | 32 → 16 | 0 → 16 | 32 → 16 |
| Text and current wrist | 32 → 32 | 0 → 0 | 32 → 32 |
| Text and all three images, as sent to 2B | 32 → 32 | 0 → 0 | 32 → 32 |
| Mean absolute RGB difference and calibration cut, as seen by the tool | 32 → 3 | 0 → 3 | 32 → 16 |

Each row refers to the same 32 decisions **per wording**. The separate counts agree across wordings; do not add them. The stale front-only packet is identical for two different amounts of lost movement, requiring opposite choices. There is no better front-only decision on this sample. The model also received a current wrist image: its packets did **not** collapse this way. Distinct pixels do not establish whether a decoder can use the difference or if preprocessing preserves it. Do not apply the front-only limit to that model, to a controller with memory or additional telemetry, or to a larger action menu.

```sh
python -B -I -S experiments/shared/codex-481-rua-camera-age/bound481.py --expect 2206b8414cc326b3c83b0225e7a103c42efcb4f7a2537831a9f5ed3d3cb33901
```
