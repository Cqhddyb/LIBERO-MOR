# Did the live host obey the supervisor, including wrong answers?

[Registration](../2026-12-31-codex-321-rua-tabletop-live.md) · [Counts](card.json) · [Receipts](fixture.json.gz) · [Host](run321.py) · [Independent join](read321.py)

**Yes for 16 scripted positions. This is a simulation qualification, not a model evaluation.** The four pilot tables each have one object pair and two first deliveries crossed with two user instructions. The test uses canned answers to exercise the interface, including an intentionally wrong second route in eight positions. It does not measure the success rate of a learned supervisor.

| Check | Observed |
|---|---:|
| Physical episodes matched to a separately sealed [four-arm control](../codex-319-rua-tabletop-controls/README.md) | 16 / 16 |
| Grants delivered and returned on the due control tick | 48 / 48 |
| Applied samples independently replayed | 13,440 / 13,440 |
| Host questions at ticks 280 and 560 | 32 |
| Inner questions, including two on the first observation | 48 |
| Fresh front/wrist pairs produced during live control | 64 |
| Independently rendered pairs during action replay | 32 |
| Wrong second routes preserved without correction | 8 / 8 |

The host retains one renderer per session, not a past observation. It produces a witness and a publication separately at each decision, checks the same physical boundary, and counts camera and worker time independently. The two first subquestions use the same publication. The second decision uses the next publication; its answer is not derived from the first. A separate process pool replays only the delivered continuous actions. The offline comparison then opens the control outcomes, which were absent from the host bundle, and compares the selected path and verdict under the actual user goal. All four arms were exercised four times each.

```sh
python -B -I -S experiments/shared/codex-321-rua-tabletop-live/read321.py verify
```

This checks the public receipts and post-run reference match without accessing a simulator. Private commands and raw camera observations are not distributed. No GPU, learned model or participant timing claim is implied.
