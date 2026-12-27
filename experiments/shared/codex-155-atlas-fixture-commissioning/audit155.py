"""Recount every development attempt; lock one last controller per operation for a separate study."""
from __future__ import annotations

from math import isfinite

import run155 as r
from run155 import HERE, art, dev, encode, need, read, sha

PINS = {
    'v1': '41eb96c2cbfaaafcbefc03edf59cb7956033bbdebf263166d464426a0a9f40c7',
    'v2': 'de42e19829d6c78b3e660d94a311447f079a9b1e5cb3a5b715af72a389fefe1d',
    'v3': '5a22be0b4356ffab1c440da2615f67879905e4e81c1cc5532af64525f8619e90',
    'v4': 'c08c42850667f118e6a77ef8ba18a1bac952f2d7423df1faa0b2c81caa78adda',
}
INTERNAL = {1: '3fa6fd629e1feba5e6f26d0287cdef072dd48f8f15d19605411f1813ecdd19d7',
            2: '37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570'}


def separation(edges, axis):
    need(axis in (0, 1, 2) and isinstance(edges, list), 'expected drawer contact list')
    distances = []
    for a, b, d in edges:
        need(type(a) is type(b) is int and a != b and {a, b} <= {-1, 0, 1, 2} and
             type(d) is float and isfinite(d), 'invalid cabinet contact')
        if axis in (a, b):
            distances.append(d)
    return dict(samples=len(distances), negative=sum(d < 0 for d in distances),
                min_m=min(distances) if distances else None)


def audit():
    attempts, last = [], {}
    for v, pin in PINS.items():
        rows = read(HERE/(v+'.json'))
        need(sha(encode(rows)) == pin, 'different published attempts')
        for i, score in zip(r.CASES[v][1], r.verify(rows, v), strict=True):
            op = dev.roster()[i][2]
            target = (*art.LEVELS, 'knob')[art.axis(op)]
            item = dict(op=op, version=v, contact=score['contacts'][target]['ticks'],
                        stable=score['task']['first_stable'][op], terminal=score['task']['terminal'],
                        clear=score['withdrew'], witness=score['witness'])
            if v == 'v4':
                item['initial'] = separation(read(HERE/f'internal{i}.json', INTERNAL[i]), art.axis(op))
            attempts.append(item)
            last[op] = v
    need(len(attempts) == 17 and len(last) == 8, 'incomplete development')
    return attempts, last


if __name__ == '__main__':
    items, controls = audit()
    for row in items:
        print(row)
    print('Attempts:', len(items), 'Operations:', len(controls), 'Latest per operation:', controls)
