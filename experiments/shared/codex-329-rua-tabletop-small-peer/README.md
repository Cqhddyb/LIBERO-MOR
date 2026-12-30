# A small visual supervisor on the four-table pilot

[Registration](../2026-12-31-codex-329-rua-tabletop-small-peer.md) · [Independent reader](audit329.py) · [CPU worker](worker329.py) · [Host contract](../codex-322-rua-tabletop-participant/README.md) · [Public report definitions](../codex-328-rua-tabletop-audit/README.md)

This is a two-view supervisor choosing between fixed skills. It has no state, physical labels, goal code, prior calls, branch library or evaluator in its input. It is neither a new native VLA nor an unrestricted coding agent. The pilot has one object pair and four resets. The controls are public; this is a development evaluation.

## Recorded pilot: the right first command need not mean two right answers

[Qualification](gate.json.gz) · [Host](pilot/ledger.json.gz) · [Worker](pilot/worker.json.gz) · [Independent receipt](pilot/receipt.json.gz) · [Joined report](pilot/card.json)

The 2B supervisor finished **4/16** positions strictly. All four also met the low-impact and transport-witness tests. In 6/16 positions it chose correctly whether to leave A alone or retry. Only **one** of those six choices came from two correct answers. In the other **five**, the reported location and the requested destination were both reversed. Comparing two reversed labels preserves their agreement or disagreement. This describes the observed answers, not the model's internal reasoning.

| Check | Count | Denominator |
|---|---:|---|
| Correct reported location | 2/16 | 8 distinct first observations, each asked twice; 1/8 distinct correct |
| Correct requested location | 8/16 | Includes three abstentions |
| Correct second destination | 8/16 | 13 asked, including two abstentions |
| Strict finish, A initially right / wrong | 3/8 and 1/8 | Same four tables |
| Correct commands and strict finish on both starts | 1/6 | Same instruction, required switch |
| Correct commands and strict finish on both goals | 0/6 | Same first observation, required switch |

The first loss of a strict option occurred before either choice in 1 case, at the first in 10 (3 ties, 7 choices closing the last good continuation) and at the second in 1 (a tie). Four finished. Both second-stage ties count as stops, but one followed an already lost opportunity. No position was dropped. There were 40/40 on-time returns, 8 unissued blocks, and 11,200 ticks of independent replay in addition to 11,200 online ticks. The 560 s simulated clock is not a wall-time deadline. Of 264.436 s in the control loop, host waiting accounted for 24.924 s, including 24.575 s for the inner exchanges and within them 24.118 s of worker service. There were 45 calls, 37 distinct. No answer was reused.

```sh
D=experiments/shared/codex-329-rua-tabletop-small-peer
python -B -I -S "$D/audit329.py" verify "$D/pilot" \
  --seal 4dde074112bfaf81de16243ad5ea1eb9822643d14c65ff147bf4faf93dba308c \
  --anchor e4ea4ed9efd614eec7e942d63bb4b3989e9e928e3986da1b4deaff98eec79d77
```

The joined SHA-256 is `20fddac20c24d57117dc302c4c5187ea05fa8d4fd6b44f825e98d2512d50e051`. The independent worker evidence is additional to the [generic reader](../codex-328-rua-tabletop-audit/README.md), which correctly leaves service unknown without those receipts.

**Post-run descriptive check.** All four strict finishes belonged to the two-wrong group. To check the overlap after verifying the archives above, run this Python snippet at the checkout root. No new trial or new ranking metric is implied.

```python
import sys
sys.path.insert(0, 'experiments/shared/codex-329-rua-tabletop-small-peer')
import audit329 as a
t = a.t
rows = t.archive(a.HERE/'pilot/ledger.json.gz')['records']
bank = t.panel.read(t.panel.CONTROL/'pilot.json.gz')
locations, overlap = {}, []
for (q, _, _), row in zip(t.inputs(), rows, strict=True):
    start = 4 * (q['index'] // 2)
    arms = t.fresh.control(q, row, bank[start:start+4])
    event = row['events'][0]
    flags = t.first_readouts(q, arms['keep']['start'], event)
    key = event['calls'][0]['question']
    assert locations.setdefault(key, flags['location_correct']) == flags['location_correct']
    if (row['receipt']['outcome'] or {}).get('strict'):
        overlap.append(flags['both_wrong_action_correct'])
print(sum(locations.values()), len(locations), sum(overlap), len(overlap))  # 1 8 4 4
```

## Prepare a fresh worker directory

```sh
D=experiments/shared/codex-329-rua-tabletop-small-peer
python -B -I -S -m unittest discover -s "$D"
python -B -I -S "$D/audit329.py" prepare fresh-peer
```

The four-file bundle contains the CPU worker, the two-field protocol codec from [320](../codex-320-rua-composed-peer/README.md), and the verifier and [2B snapshot](../codex-283-rua-visual-tool-binding/snapshot.json) from 283. Only the codec and verification helpers are used. The CPU participant does not use the 8B profile or the device-specific inference functions. Run only the isolated bundle with no repository or scoring files accessible to the worker. Use the exact dependencies in `worker329.py`, Python 3.12.16, offline mode, eight CPU threads and a clean working directory. Supply the absolute path to the exact snapshot with no extra files.

```sh
export CUDA_VISIBLE_DEVICES='' HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export OMP_NUM_THREADS=8 MKL_NUM_THREADS=8 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
python -I -B -u worker329.py "$WEIGHTS" synthetic check
```

The two warm-ups and four repeated checks on black images are not tasks. Before testing, freeze the communication anchor (timings excluded), the CPU profile and the executable relay. The worker accepts the registered anchor instead of `check` for a single live conversation in a **new** directory. Use the 322 host and an isolated persistent relay after warm-up. The 322 enrollment is generic; use the separate 329 reader to verify the gate and per-call receipts as well. A joined receipt verifies consistency, not the integrity of an untrusted machine. Never sum worker service with the host's wait; each wait already includes its worker exchange.
