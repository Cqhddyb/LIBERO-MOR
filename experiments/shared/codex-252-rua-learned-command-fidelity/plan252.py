"""Only approved first-controller traces. No access to retry outcomes or policy queries."""
from __future__ import annotations

from collections import Counter
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/'codex-201-rua-outcome-blind-holds'), str(HERE.parents[2]/'scripts')]
import card201 as history
from card201 import p, source, read, sha, encode, save, need
import vla_diag_rua_suffix_codec as api

PARENT = '71d1ed38cb69be3c8bf88875a9f623e58862459f530d35d879ac3db032e2a933'
SCREEN = '49aa0eb58c85b7d0045bea0deb6645f51b17cb30393e836046447f7f7cd5bc11'
TAPES = 'ee5a16cadc0738fef8f497e852e82870372887eb32eeac245b59f194ca1c6c21'
SOURCES = ('tbd','molmo')
MODES = ('q127','q7')


def freeze():
    screen = history.check()
    need(p.locked()[1] == PARENT == screen['roster'] and api.pin(screen) == SCREEN and screen['full_score'] is None
         and not screen['pending'] and screen['withheld'] == history.screened_out(), 'unbound screening')
    slots = [i for i in range(136) if i not in screen['withheld']]
    tapes = read(HERE/'tapes.json')
    need(api.pin(tapes) == TAPES and [r['slot'] for r in tapes] == slots and len(tapes) == 126,
         'unverified tape inventory')
    parents = [m for k in SOURCES for _, m in source.catalog(k).values()]
    known = {m['commands'] for m in parents}
    existing = {m['key'] for m in parents}
    groups, issued = [], set()
    for n,x in enumerate(tapes):
        i = x['slot']
        trial,handover,m = p.task(i)
        need(x['source'] == m['source'] == SOURCES[n%2] and x['original'] == m['prefix']['commands']
             and x['original'] in known and m['parent'] in existing and
             m['receipt'] == screen['ledger'][str(i)]['parent'] and sha(encode(handover)) == m['reset'], 'source')
        if n % 2 == 0:
            groups.append(dict(reset=m['reset'], scene=m['scene'], init=m['init'], goal=m['goal'], rows=[]))
        group = groups[-1]
        need(all(group[k] == m[k] for k in ('reset','scene','init','goal')) and i % 2 == n % 2 and
             trial.goal in ('ap','ar','bp','br'), 'crossed source')
        keys = {}
        for mode in MODES:
            key = api.pin(dict(schema='rua-suffix-actions-v1',reset=m['reset'],goal=m['goal'],commands=x[mode],ticks=280))
            need(x[mode] not in known and key not in issued|existing, 'duplicate commands or physical key')
            known.add(x[mode])
            issued.add(key)
            keys[mode] = key
        group['rows'].append(dict(slot=i,source=x['source'],parent=m['parent'],physical=m['receipt'],keys=keys))
    need(len(groups) == len({g['reset'] for g in groups}) == 63 and len(issued) == 252 and
         len({r[k] for r in tapes for k in ('original',*MODES)}) == 378, 'incorrect inventory')
    return dict(schema='rua-learned-suffix-v1',original=PARENT,screen=SCREEN,tapes=TAPES,
                excluded=screen['withheld'],hz=20,horizon=280,unchanged=120,groups=groups)


@lru_cache(None)
def locked():
    plan = read(HERE/'plan.json')
    need(encode(plan) == encode(freeze()), 'changed source or plan')
    return plan,api.pin(plan)


if __name__ == '__main__':
    if sys.argv[1:] == ['--freeze']:
        save(HERE/'plan.json',freeze())
    plan, stamp = locked()
    print(stamp, len(plan['groups']), Counter(g['scene'].split('--')[0] for g in plan['groups']))
