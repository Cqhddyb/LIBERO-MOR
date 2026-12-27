"""Validate synchronous grants and physical continuity, not skill success."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

from stress115 import HERE, PROTOCOL, PIN, WIDTH, encode, live, need, roster, sha, validate, wave_check

PILOT = '5fc81c45b39b68989190bcc8087b64501a5294b659b5fe61fb6e95891ec2f9c3'
PLAN = '0db7645752456a9242403269109f2e5c0ec9e064f469d54342a4410c73fd0971'


def pack(records):
    return b''.join(encode(r)+b'\n' for r in records)


def summary(records):
    rows, jobs = roster()
    need(sha(encode(jobs)) == PLAN and len(records) == len(jobs) and sha(pack(records[:WIDTH])) == PILOT,
         'pilot, plan or panel changed')
    for job, row, receipt in zip(jobs, rows, records, strict=True):
        validate(job, row, receipt)
    overlap = [wave_check(records[i:i+WIDTH]) for i in range(0,len(records),WIDTH)]
    grants = [e for r in records for e in r['events']]
    denials = [d for r in records for d in r['denials']]
    totals = {key:sum(r[key] for r in records) for key in ('steps','requests','captures','hits','renders')}
    totals.update(grants=len(grants), returns=sum(e['returned'] and e['can_act'] for e in grants),
                  direct_resumes=sum(b['writer']=='direct' and b['start'] in (140,260)
                                     for r in records for b in r['blocks']),
                  by_reason=dict(Counter(e['reason'] for e in grants)), rejected=len(denials),
                  by_rejection=dict(Counter(d[1] for d in denials)))
    return dict(protocol=PROTOCOL, plan=PLAN, archive=PIN, ledger=sha(pack(records)), workers_per_wave=WIDTH,
                concurrent_waves=sum(t > 0 for t in overlap), expected_waves=len(overlap),
                physical_replays=len(records), new_model_trials=0, new_model_calls=0, totals=totals)


def export(source):
    need(len(list(source.glob('*.json'))) == 32, 'incomplete replay set')
    records = [json.loads((source/f'{i:02d}.json').read_bytes()) for i in range(32)]
    report = summary(records)
    need(not (HERE/'card.json').exists(), 'card already exists')
    with (HERE/'replays.jsonl.gz').open('xb') as f:
        f.write(gzip.compress(pack(records), mtime=0))
    live.save(HERE/'card.json',report)


def check():
    raw = gzip.decompress((HERE/'replays.jsonl.gz').read_bytes())
    report = summary([json.loads(line) for line in raw.splitlines()])
    need(sha(raw) == report['ledger'] and encode(report)+b'\n' == (HERE/'card.json').read_bytes().replace(b'\r\n',b'\n'),
         'ledger or result changed')
    return report


def display(report):
    t = report['totals']
    print(f"115 | {report['concurrent_waves']}/{report['expected_waves']} four-way barriers | "
          f"{t['returns']}/{t['grants']} hand-backs, {t['direct_resumes']} direct resumptions | "
          f"{t['rejected']} rejected writes | {t['steps']} replayed ticks, no new model trials")


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--export', type=Path)
    a = p.parse_args()
    if a.export:
        export(a.export)
    display(check())
