# What did the fine-tuning sampler actually show the model?

[Registration](../2026-12-27-codex-146-supervision-exposure.md) · [Snapshot ledger](coverage.json) · [Original intervention and fit checks](../codex-030-benchmark-execution/factor_card.md) · [Stage index](../../../scripts/vla_diag_supervision.py)

The three requested targets and the pick-to-basket template were sampled in
**every** audited update run. Only D0 lacks supervision for the swapped
layout. No request qualifies as a held-out **target** here. Its zero-shot
score is **undefined**, not zero. Earlier training and visual familiarity
are unknown. A bystander in an image is not a supervised target.

## Audit the sampler and pair the outcomes

```sh
D=experiments/shared/codex-146-supervision-exposure
python "$D/coverage146.py"
python -m unittest discover -s "$D"
```

This CPU recount checks the original corpus, training and validation receipts,
regenerates each microbatch index stream, checks its digest and joins the
terminal results by training arm, seed, update budget and weight digest. It
does not reload private images, pretrained weights or demonstration files.

* D0 used 120 original demonstrations. D1 used 60 original and 60 swapped;
  this changes both images and supervised actions. Both selected 40 per target
  from a bank of 180. A0 used native attention; A1 blocked visual queries
  from attending to language keys. All began from A0-trained weights.
* At 450 / 1,200 updates there were 7,200 / 19,200 sampled supervision
  positions, 60 / 160 per demonstration and 2,400 / 6,400 per target. D0
  spread these positions over six source–template–target–layout combinations,
  D1 over twelve. Starts 20–39 were for training and 40–49 for validation.
* The 24 snapshots are two correlated budgets from 12 runs. The 2,880
  validation requests reuse the **same 30 source starts** across snapshots;
  the two unupdated controls (240 requests) are not new training streams.
  Each row below pairs original and swapped requests for the same source,
  start index and target within a snapshot, then sums over three training
  seeds. There are 180 pairs per row, **not** 180 independent scenes.

| Updates | Arm | Correct first grasp, original → swapped | Lost / gained | Both | Terminal strict, original → swapped | Lost / gained | Both |
|---:|---|---:|---:|---:|---:|---:|---:|
| 450 | A0D0 | 59 → 15 | 59 / 15 | 0 | 8 → 5 | 8 / 5 | 0 |
| 450 | A0D1 | 17 → 21 | 17 / 21 | 0 | 5 → 4 | 5 / 4 | 0 |
| 450 | A1D0 | 64 → 13 | 64 / 13 | 0 | 8 → 1 | 8 / 1 | 0 |
| 450 | A1D1 | 20 → 19 | 20 / 19 | 0 | 1 → 0 | 1 / 0 | 0 |
| 1,200 | A0D0 | 67 → 12 | 62 / 7 | 5 | 9 → 2 | 9 / 2 | 0 |
| 1,200 | A0D1 | 34 → 45 | 32 / 43 | 2 | 1 → 18 | 1 / 18 | 0 |
| 1,200 | A1D0 | 65 → 8 | 63 / 6 | 2 | 7 → 2 | 7 / 2 | 0 |
| 1,200 | A1D1 | 35 → 45 | 32 / 42 | 3 | 3 → 13 | 3 / 13 | 0 |

A net gain of 11 first grasps in the 1,200-step A0D1 layout comparison hides
32 losses and 43 gains. Only **two** pairs were correct in both layouts.
No pair retained terminal strict on both sides. None of the 24 snapshots
passed the fit control. These are descriptive changes, not proof that a
specific architecture or missing training data caused the failures.

## Use the index on another audited training stage

```python
from scripts.vla_diag_supervision import Example, Stage

# Supply authenticated digests and aggregate the actual sampled positions.
x = Example('table', '20', 'pick', 'apple', 'original')
y = Example('table', '40', 'pick', 'cup', 'original')
index = Stage(stage='adaptation', weights=checkpoint_sha, evidence=receipt_sha,
              samples=[(x, 10)], expected=12, complete=False)
result = index.lookup(y, weights=checkpoint_sha)
assert result['template']['status'] == 'observed'
assert result['target'] == {'status': 'unknown', 'count': None}
```

Only an audited complete sampler can yield `absent_in_stage`. Authenticate
its completeness and the checkpoint independently. The index does not
establish absence across stages, prove that the model saw a particular
pixel, or certify object-level zero-shot generalization on its own.

For the complementary contrast (fixed layout, different requested targets),
see the [target-pair gate and 1,440 checks](../codex-148-target-pair-gate/README.md).
