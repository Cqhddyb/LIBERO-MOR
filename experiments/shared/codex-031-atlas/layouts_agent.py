"""AT09f: evaluate only the 32 non-development-start cases, reference AT09e once."""
from __future__ import annotations

import json
from collections import Counter

from bank_audit import HERE, encode, need, sha
import live_agent as live

PROTOCOL = 'AT09f-frozen-agent-layouts-v1'
DEV = '74fc84e23aabe03e09c5d245217c5b3e16d33ce3c97806c31ad27136bfa84565'
PLAN = [live.Case(i, c.item, c.switch, c.fault) for i in (0, 2, 3, 4) for c in live.PLAN]


def development():
    raw = (HERE/'live_agent.json').read_bytes().replace(b'\r\n', b'\n')
    need(sha(raw) == DEV, 'development receipt changed')
    doc = json.loads(raw)
    need(encode(live.report(doc['rows'], HERE/'worker_check.json'))+b'\n' == raw, 'development recount')
    keys = {c.key for c in PLAN}
    need(len(keys) == 32 and keys.isdisjoint(r['key'] for r in doc['rows']), 'already dispatched')
    return doc


def breakdown(rows):
    def choices(subset):
        return dict(Counter(live.words(r)[2] for r in subset))
    groups = {}
    for i in sorted({r['init'] for r in rows}):
        selected = [r for r in rows if r['init'] == i]
        groups[str(i)] = dict(scores=live.count(selected),
                              normal=choices([r for r in selected if not r['fault']]),
                              fault=choices([r for r in selected if r['fault']]))
    return groups


def report(rows, gate_path):
    dev = development()
    doc = live.report(rows, gate_path, plan=PLAN, protocol=PROTOCOL)
    combined = dev['rows'] + rows
    joined = live.report(combined, gate_path, plan=live.PLAN+PLAN, protocol=PROTOCOL)
    doc['development'] = DEV
    doc['by_start'] = breakdown(combined)
    doc['combined'] = joined['summary']
    need(len(doc['by_start']) == 5 and len(combined) == 40 and dev['worker'] == doc['worker']
         and dev['synthetic_gate'] == doc['synthetic_gate'], 'profile or layout drift')
    return doc


if __name__ == '__main__':
    development()
    live.main(plan=PLAN, protocol=PROTOCOL, runner=__file__, summarize=report, description=__doc__)
