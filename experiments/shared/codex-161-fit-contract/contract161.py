"""Recount registered in-sample commands and masked label slots, without Torch."""
from collections import Counter
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'codex-152-target-rotation'))
import protocol152 as p
import receipts152
from protocol152 import digest, encode, require
from rebuild151 import evidence

VERSION = 'fit-contract-v2'
CONVERTER = '2b97131f34c4881e93e7b864091637fac8ce1642a6620ed9330e84372e113640'
TRAINING = '8d9907914dbb9bdd2dca181a5faa73cc253d1f10a6fbf6b9cb2074dd68958050'
NORM = '5b610f5be7d3bcf371d52e3ccca433846c9ef49adca84ba5ef3c54ad8809338e'
# codex-004/oracle.py; no simulator imports.
PHASES = dict(approach=36, descend=29, close=14, lift=31, carry=55, lower=22, release=12, retreat=21, settle=15)
TICKS = [phase for phase, length in PHASES.items() for _ in range(length)]
N, W, K = len(TICKS), p.CHUNK, 10


@lru_cache(None)
def inputs():
    training = p.read(p.HERE / 'training.json')
    require(digest(training) == TRAINING, 'training record changed')
    receipts152.verify(training)
    items = {}
    for held in range(3):
        arm = p.spec(held)['samples']
        for i, t in p.controls(held):
            src = arm[i]
            key = tuple(src['key'])
            name = p.DEV[p.corpus.target_id(key)]
            row = dict(sample=src, token=training[held]['token_pins'][name])
            require(t == 0 and src['files'] == evidence()[key][0]['files'] and
                    items.setdefault(key, row) == row, 'inconsistent input')
    require(len(items) == 12 and len({k[:2] for k in items}) == 6 and
            Counter(p.corpus.target_id(k) for k in items) == {0:4, 1:4, 2:4}, 'wrong fit roster')
    return [items[k] for k in sorted(items)]


def weights():
    result = []
    for h in range(3):
        times = [u for _, u in p.positions(h)]
        # Count how many labeled windows actually cover each reference tick.
        starts = Counter(times)
        cover = [sum(starts[u] for u in range(max(0,t-W+1), t+1)) for t in range(N)]
        rows = {phase:dict(ticks=n, starts=sum(starts[t] for t, q in enumerate(TICKS) if phase == q),
                           labels=sum(cover[t] for t,q in enumerate(TICKS) if phase == q))
                for phase, n in PHASES.items()}
        result.append(dict(by_phase=rows, valid=sum(cover), padded=len(times)*W - sum(cover),
                           loss_divisor_per_window=W*32, active_physical=sum(cover)*7,
                           active_extra=sum(cover)*25, first=cover[0], last=cover[-1]))
    require(all(x == result[0] for x in result), 'time mismatch across rotations')
    return result[0]


def ids(lane):
    require(type(lane) is int and lane in (0,1), 'invalid lane')
    return [0] if lane == 0 else list(range(1,12))


def plan(lane):
    return dict(version=VERSION, parent=TRAINING, norm=NORM, converter=CONVERTER, base=digest(p.net.BACKBONE),
                code=digest(p.net.IMPLEMENTATION), ids=ids(lane),
                sources=[digest(inputs()[i]) for i in ids(lane)], window=W, execute=K, ticks=N)


def expected(i):
    return dict(index=i, windows=N, valid=sum(min(W, N-t) for t in range(N)), padded=W*(W-1)//2,
                executed_slots=sum(min(K,N-t) for t in range(N)),
                positive=sum(65 <= j < 187 for t in range(N) for j in range(t,min(N,t+K))),
                reduction_checks=N, inputs_equal=N, token=inputs()[i]['token'])


def verify(doc, lane, pilot=None):
    require((lane == 0 and pilot is None) or (lane == 1 and p.pins_ok(pilot)), 'pilot pin')
    target = dict(plan=plan(lane), pilot=pilot, rows=[])
    for i, row in zip(ids(lane),doc['rows'],strict=True):
        summary = expected(i)
        for key, limit in [('state_error',1e-5),('label_error',1e-5),('decoded_error',1e-6)]:
            val = row[key]
            require(type(val) is float and 0 <= val <= limit, 'codec error out of bounds')
            summary[key] = val
        require(p.pins_ok(row['trace']), 'missing input trace')
        target['rows'].append(dict(summary, trace=row['trace']))
    require(len({r['trace'] for r in target['rows']}) == len(ids(lane)) and encode(doc) == encode(target),
            'unexpected contract receipt')
    return digest(doc)


PINS = ['d663a53de7be42e3c86e02f0723639075c8e4687ce6ca9a601862f916cd6629f',
        '257e310354d60590743a16965f9eb71e11fc08ec9365dac422c04291dae4f043']


def recount():
    a, b = [p.read(HERE / name) for name in ('pilot.json', 'remaining.json')]
    pin = verify(a,0)
    rest = verify(b,1,pin)
    require([pin,rest] == PINS, 'archived processor results changed')
    rows = a['rows'] + b['rows']
    require(len({r['trace'] for r in rows}) == 12, 'repeated trace')
    totals = {key:sum(r[key] for r in rows) for key in
              ('windows','valid','padded','executed_slots','positive','inputs_equal','reduction_checks')}
    worst = {key:max(r[key] for r in rows) for key in ('state_error','label_error','decoded_error')}
    return dict(version=VERSION, receipts=[pin,rest], totals=totals, worst=worst,
                training_per_arm=weights(), fresh_predictions=0, new_rollouts=0, ood_eligible=False)


if __name__ == '__main__':
    print(encode(recount()).decode())
