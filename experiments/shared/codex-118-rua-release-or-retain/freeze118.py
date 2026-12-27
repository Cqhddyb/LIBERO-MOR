"""All held-target starts from 117, not a subset selected by final success."""
from __future__ import annotations

import gzip
import json
import sys

from replay118 import ACTIONS, HERE, PROTOCOL, discriminates, encode, live, need, sha, verify
sys.path.insert(0,str(HERE.parent/'codex-117-rua-takeover-rescue'))
import card117 as prior
from exam116 import write


def roster():
    report = prior.check()
    spec,rows = prior.frozen.check()
    old = json.loads(gzip.decompress((prior.HERE/'branches.json.gz').read_bytes()))
    extras = {i['primary']['key']:i['primary']['outcomes'] for i in old['branches']}
    states = []
    for row,info in zip(spec['conditions'],report['conditions_detail'],strict=True):
        if not info['eligible'] or not info['fault']:
            continue
        r = rows[row['alias']]
        d = r['online']['decisions'][2]
        jobs = {}
        for action in ACTIONS:
            ref = spec['evidence'][row['buttons'][action]]
            p = (rows[ref['key']]['physical'] if ref['origin']=='116' else extras[ref['key']][row['goal']])
            need(p['prefixes']==r['physical']['prefixes'] and p['target_mask']==3, 'different initial grip')
            proof = {k:p[k] for k in ('commands','requested','states','target_mask')}
            proof.update(prefix=p['prefixes']['240'],process=sha(encode(p['process'])),strict=p['process']['terminal']['strict'])
            jobs[action] = dict(key=sha(encode([PROTOCOL,row['buttons'][action],proof])),origin=ref['origin'],
                                source=ref['key'],init=row['init'],goal=row['goal'],proof=proof)
        states.append(dict(parent=r['key'],query=d['reply']['query'],rgb=d['rgb'],opening=d['opening'],jobs=jobs))
    need(len(states)==len({s['query'] for s in states})==6, 'opportunity count drift')
    return dict(protocol=PROTOCOL,prior=report['ledger'],states=states)


def checked():
    spec = roster()
    raw = (HERE/'motions.json').read_bytes().replace(b'\r\n',b'\n')
    need(encode(spec)+b'\n'==raw,'schedule drift')
    return spec['states'],sha(raw)


def audit(states,records):
    need(len(records)==len(states),'incomplete review')
    tables = []
    for state,items in zip(states,records,strict=True):
        need(set(items)==set(ACTIONS),'missing branch')
        table = {a:verify(state['jobs'][a],items[a]) for a in ACTIONS}
        tables.append(dict(parent=state['parent'],table=table,discriminates=discriminates(table)))
    return tables


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        write(HERE/'motions.json',roster())
    states,pin = checked()
    print('states',len(states),'pinned',pin)
