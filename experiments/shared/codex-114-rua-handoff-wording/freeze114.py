"""A timestamped receipt is not a completion verdict. Freeze by source and segment."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'codex-107-rua-frozen-feedback-recovery'))
import freeze107 as source
from freeze107 import encode, live, need, parent, sha, write

PROTOCOL = 'atlas-placement-receipt-wording-v1'
ARMS = ('returned', 'completed')
PIN = '9efb50d9a10c1584b350dc90a9fe9b218dee9be172bca2d71867b5d7b0518fbd'


def control_receipt(rows):
    expected = [[t, 20, t+20, 280-t-20] for t in range(140, 240, 20)]
    need(encode(rows[7:12]) == encode(expected), 'incomplete or non-consecutive placement return')
    return sha(encode(expected))


def read_note(arm):
    need(arm in ARMS, 'unknown wording')
    text = ('Historical controller log for ticks 141-240 only. Placement call status: '+arm+
            '. Executed 100/100 requested control ticks. Control returned at tick 240.')
    return dict(text=text, digest=sha(text.encode()))


def build(rows):
    need(len(rows) == 32 and {r['init'] for r in rows} == {0, 2, 3, 4}, 'changed suite')
    jobs = []
    for j in range(0, 32, 2):
        for arm in (ARMS if j % 4 == 0 else ARMS[::-1]):
            for i in (j, j+1):
                row = rows[i]
                need(row['key'] == parent.PLAN[i+8].key and row['fault'] is bool(i%2), 'wrong case')
                segment = control_receipt(row['online']['receipts'])
                note = read_note(arm)['digest']
                key = sha(encode([PROTOCOL, row['key'], segment, note]))
                queries = [d['reply']['query'] for d in row['online']['decisions'][:3]]
                jobs.append(dict(index=i+8, arm=arm, key=key, segment=segment, note=note, parent=row['key'],
                                 prefix=row['physical']['prefixes']['240'], queries=queries))
    need(len({job['key'] for job in jobs}) == 64, 'duplicate key')
    return dict(protocol=PROTOCOL, parent=source.PARENT, notes={a: read_note(a) for a in ARMS}, jobs=jobs)


def checked():
    rows = source.source()[1]
    doc = build(rows)
    raw = (HERE/'freeze.json').read_bytes().replace(b'\r\n', b'\n')
    need(sha(raw) == PIN and raw == encode(doc)+b'\n', 'wrong schedule')
    return doc, rows


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--freeze', action='store_true')
    if ap.parse_args().freeze:
        write(HERE/'freeze.json', build(source.source()[1]))
        print(sha((HERE/'freeze.json').read_bytes()))
    else:
        print(len(checked()[0]['jobs']), PIN)
