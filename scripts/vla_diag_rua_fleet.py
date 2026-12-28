"""Compare serial and four-instance release hand-backs on one monotonic clock.

No simulator, model, pixels or state dumps required. The evaluator is trusted
for its process-to-slot assignment, timestamps and recorded stream digests.
"""
from __future__ import annotations

import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re

VERSION = 'rua-release-fleet-v1'
STAMPS = ('start', 'waiting', 'submitted', 'sent', 'resumed', 'finish')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def pin(value):
    data = json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    return sha256(data).hexdigest()


def signature(value):
    return type(value) is str and re.fullmatch('[0-9a-f]{64}', value) is not None


def run_key(key, mode):
    return pin([VERSION, key, mode])


def writer_plan(answer):
    require(answer in ('RETRY', 'RETRACT'), 'unexpected recovery')
    return 'S' * 12 + ('D' if answer == 'RETRY' else 'S') + 'S'


def check_trace(trace, expected):
    require(set(trace) == set('views packet decision writers returned requested commands states'.split())
            and all(signature(trace[k]) for k in ('packet', 'requested', 'commands', 'states')),
            'incomplete motion or question')
    require(len(trace['views']) == 4, 'expected both cameras at 0/140/240/280')
    for view in trace['views']:
        require(set(view) == {'rgb', 'opening'} and type(view['opening']) is float and 0 <= view['opening'] <= 1
                and type(view['rgb']) is list and len(view['rgb']) == 2 and all(map(signature, view['rgb'])),
                'invalid public observation')
    writers = writer_plan(trace['decision'])
    returns = [i * 20 for i, w in enumerate(writers, 1) if w == 'S']
    require(trace['writers'] == writers and pin(trace['returned']) == pin(returns), 'wrong owner or hand-back')
    require(pin(trace) == expected, 'different observations, recovery, grants, command or state stream')


def check_run(row, spec, mode, slot, previous, limit):
    ep = run_key(spec['key'], mode)
    require(set(row) == {'episode','slot','ns','camera_ns','sensors','guard','trace'} and
            row['episode'] == ep and type(row['slot']) is int and row['slot'] == slot, 'wrong slot or reset')
    require(row['guard'] == dict(cross=mode == 'fleet', prior=previous.get(slot), spent=True)
            and type(row['guard']['spent']) is type(row['guard']['cross']) is bool,
            'missing wrong-slot, previous-episode or spent-ticket rejection')
    ns = row['ns']
    values = [ns[k] for k in STAMPS]
    require(set(ns) == set(STAMPS) and all(type(v) is int and v >= 0 for v in values)
            and all(a < b for a, b in zip(values, values[1:])) and values[-1] - values[0] < limit,
            'missing order or late episode')
    require(type(row['camera_ns']) is int and 0 < row['camera_ns'] <= values[-1] - values[0] - (values[4] - values[1])
            and pin(row['sensors']) == pin(dict(requests=16, captures=8, hits=8)), 'sensor accounting changed')
    check_trace(row['trace'], spec['expected'])
    previous[slot] = ep
    return ns


def score(plan, ledger):
    """Require all registered waves, including non-successes. Never drop an incomplete pair."""
    require(set(plan) == {'schema','limit_ns','waves'} and plan['schema'] == VERSION
            and type(plan['limit_ns']) is int and plan['limit_ns'] > 0 and type(plan['waves']) is list
            and plan['waves'] and set(ledger) == {'plan','waves'} and ledger['plan'] == pin(plan)
            and len(ledger['waves']) == len(plan['waves']), 'unregistered or incomplete ledger')
    keys, previous, windows = set(), {}, []
    end = -1
    totals = {mode:dict(runs=0, direct_ticks=0, returns=0, camera_reads=0, captures=0,
                        elapsed_ns=0, waiting_ns=0, camera_ns=0, cross=0, prior=0, spent=0)
              for mode in ('serial','fleet')}
    for spec, wave in zip(plan['waves'], ledger['waves'], strict=True):
        idx = spec['index']
        require(type(idx) is int and idx >= 0 and type(wave['index']) is int and idx == wave['index']
                and set(wave) == {'index','serial','fleet'} and len(spec['slots']) == 4,
                'wrong wave or number of instances')
        require(not windows or windows[-1]['index'] + 1 == idx, 'repeated or skipped wave')
        for s in spec['slots']:
            require(signature(s['key']) and s['key'] not in keys, 'duplicate or unregistered episode')
            keys.add(s['key'])
        for mode in (('serial','fleet') if idx % 2 == 0 else ('fleet','serial')):
            times = []
            total = totals[mode]
            for i, (s, row) in enumerate(zip(spec['slots'], wave[mode], strict=True)):
                ns = check_run(row, s, mode, i if mode == 'fleet' else 0, previous, plan['limit_ns'])
                require(ns['start'] > end, 'serial overlap or interleaved waves')
                times.append(ns)
                if mode == 'serial':
                    end = ns['finish']
                total['runs'] += 1
                total['direct_ticks'] += row['trace']['writers'].count('D') * 20
                total['returns'] += len(row['trace']['returned'])
                total['camera_reads'] += row['sensors']['requests']
                total['captures'] += row['sensors']['captures']
                total['elapsed_ns'] += ns['finish'] - ns['start']
                total['waiting_ns'] += ns['resumed'] - ns['waiting']
                total['camera_ns'] += row['camera_ns']
                for k in ('cross','prior','spent'):
                    total[k] += int(bool(row['guard'][k]))
            if mode == 'fleet':
                issued = [t['submitted'] for t in times]
                sent = [t['sent'] for t in times]
                overlap = min(sent) - max(issued)
                require(all(a < b for a,b in zip(issued,issued[1:])) and overlap > 0 and
                        all(a > b for a,b in zip(sent,sent[1:])), 'not four pending calls with reversed dispatch')
                windows.append(dict(index=idx, all_pending_ns=overlap))
                end = max(t['finish'] for t in times)
        for a,b in zip(wave['serial'],wave['fleet'],strict=True):
            require(pin(a['trace']) == pin(b['trace']), 'serial/fleet drift')
    return dict(paired=len(keys), windows=windows, modes=totals)


def read(path):
    def unique(items):
        require(len(dict(items)) == len(items), 'duplicate JSON key')
        return dict(items)
    data = path.read_bytes()
    return json.loads(gzip.decompress(data) if path.suffix == '.gz' else data, object_pairs_hook=unique)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('ledger', type=Path)
    args = parser.parse_args()
    print(json.dumps(score(read(args.plan), read(args.ledger)), sort_keys=True, indent=2))
