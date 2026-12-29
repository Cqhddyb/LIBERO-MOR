# A hand-back is not a success signal

[Plan](../2026-12-29-codex-276-rua-handback-header.md) · [Reference card](card.json) · [Standalone answers](answers.json) · [Paired metrics](../../../scripts/vla_diag_rua_handback_header.py)

A skill has returned control after an attempted placement. A 40-tick motion
budget remains. Does the **first line** of the hand-back affect the decision
to reopen in place, given exactly the same images and gripper reading?

| Label | First line |
|---|---|
| Current | A single clarification is available before placement. |
| Past | A single clarification was available before placement. |
| Returned | The placement skill has returned control to you. |

The remaining prompt, tool return, earlier commands, front/wrist pixels and
physical prefix through tick 240 are unchanged within a comparison. Returned
repeats information already in the structured grant; it gives no evidence
of physical success. Test on both a clear update and the same intent after
an externally supplied clarification. **These are two phrasings at the same
states**, not extra episodes. The header contrast is exploratory: the 275
current-text outcomes were known when designing this probe.

## Transfer results: Qwen3-VL-8B-Instruct

| User update | Header | Reopen: normal /16 | Reopen: blocked /16 | Appropriate pair /10 | Strict on both /16 | Strict /32 |
|---|---|---:|---:|---:|---:|---:|
| Clear | Current | 0 | 1 | 1 | 1 | 11 |
| Clear | Past | 0 | 1 | 1 | 1 | 11 |
| Clear | Returned | 1 | 4 | 3 | 4 | 14 |
| Supplied | Current | 0 | 1 | 1 | 1 | 11 |
| Supplied | Past | 0 | 3 | 3 | 3 | 13 |
| Supplied | Returned | 0 | 7 | 6 | 6 | 16 |

**The primary one-word change, `is` → `was`, did nothing in the clear
context** (0/32 different actions). In the supplied context two decisions
changed from withdrawal to reopening, both strict gains. The secondary
returned-control wording changed 4/32 and 8/32 actions relative to Current,
respectively. It gained three strict successes without loss on clear requests,
but the appropriate-pair count gained three and **lost one** because a
redundant normal opening need not spoil the physical result. On supplied
requests there were **six gains and one loss** in strict outcomes.

Only 21/32 decisions agreed across all six presentations. No eligible pair
had the appropriate response in all six. With Returned alone, appropriate
responses on both user phrasings held on just **1/10** eligible pairs. Do not
substitute the best wording for the published result, or attribute differences
between wrappers to architecture. The past-tense and returned-control tests
are different changes. An action change is not proof of understanding.

The reference opening rule used for a plumbing check got all 10 eligible
pairs right in every presentation but only 20/32 strict outcomes: it could
not undo the fixed upstream pickup errors. Development strict counts in
Current/Past/Returned order were 4/4/6 of eight for clear and 5/5/7 of eight
for supplied. The four transfer layouts share one scene graph.

## What to count

Use *all* 32 transfer conditions to report strict outcomes on the corresponding
measured branch. Compare matched choices, gains and losses, not only totals.
Score appropriate takeover only on paired opportunities: correct routing,
identical pre-fault history, empty fingers normally, the intervention applied
and the target still held on the interrupted side. The desired decisions
are `RETRACT` normally and `RETRY` on interruption. A redundant opening can
also succeed, so report strict on both sides separately. An invalid command
leaves the physical outcome unknown. A historical no-heading comparison in
`historical_only` uses [131](../codex-131-rua-living-hybrid/README.md) on
matched clear histories, but a different execution and decoding wrapper;
it is **not** a fourth controlled arm.

## Recount or evaluate another stateless supervisor

Python 3.10+, NumPy, Pillow. The first three commands require no simulator,
images, weights or GPU. Use fresh output paths. The final command requires a
[verified private image archive](../codex-139-rua-clean-rebuild/README.md).

```sh
D=experiments/shared/codex-276-rua-handback-header
python -B -I "$D/card276.py"
python -B -I -m unittest discover -s "$D"
python -B -I "$D/benchmark276.py" score "$D/answers.json" recounted.json
python -B -I "$D/benchmark276.py" run tree40.zip new-run \
  --worker python -B -I -S -u experiments/shared/codex-275-rua-clarify-destination/worker275.py
```

The [example](../codex-275-rua-clarify-destination/worker275.py) is a simple
opening threshold, **not a learned model**. Replace the command after `--worker`
with your trusted stateless program. Only `text` and the current front/wrist
`rgb` are sent; never provide the archive, bank, metadata, score or order
memory. One JSON response per request, with the same fingerprint convention
as [Tree-40](../codex-136-rua-interactive-tree/README.md). A subprocess is not
a security boundary. Do not retry an unresolved request.

For the published 8B model only, we reuse [275](../codex-275-rua-clarify-destination/README.md)
for Current, with [32 new dev](dev.json.gz) and [128 new transfer](transfer.json.gz)
answers for the two other lines. The gate and scorer check model identity,
source pins, both receipts and atomic input matching. Use `card276.py --archive
tree40.zip` to check packet bytes too. An external worker answers **all** 48
development and 192 transfer questions itself. The standalone scorer returns
the same six score columns, without borrowing historical responses or timing.
No model is asked to pick up, place or declare completion during this probe.
