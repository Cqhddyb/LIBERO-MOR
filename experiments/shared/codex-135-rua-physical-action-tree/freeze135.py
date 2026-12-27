"""Bind each physical path to all previous controls; never select paths by success."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
for name in ('codex-134-rua-first-view-continuation','codex-132-rua-interrupted-rescue'):
    sys.path.insert(0,str(HERE.parent/name))
import card132 as forks
import card134 as continuation
from run134 import encode, live, need, parents, room, sha, skill, wire, write

VERSION = 'rua-action-tree-135-v1'
GOALS = ('ap','ar','bp','br')
BRANCHES = 'f0cfee0f46a47b78d92e707061147cdfead656e92d5433c9a34b3d43910141ab'
PATHS = '3b0415a3b95ec5b013432b4d14f8a5385e93d64f3f8b717ebf3dfc70ffbc6363'


def route(words):
    return 'ab'[wire.OPTIONS[0].index(words[0])]+'pr'[wire.OPTIONS[1].index(words[1])]


def tools(g):
    return [wire.OPTIONS[0]['ab'.index(g[0])],wire.OPTIONS[1]['pr'.index(g[1])]]


@lru_cache(maxsize=1)
def prior():
    need(continuation.check()['ledger']==PATHS and forks.check()['ledger']==BRANCHES,'unexpected input')
    extra = json.loads(gzip.decompress((continuation.HERE/'paths.json.gz').read_bytes()))['records']
    alternate = json.loads(gzip.decompress((forks.HERE/'branches.json.gz').read_bytes()))['branches']
    spec,_ = forks.frozen.checked()
    # Full matched rows, including duplicates, are checked again against each finished leaf.
    sources = defaultdict(list)
    for kind,rows in [('live',parents()[1]),('changed',extra)]:
        for item in rows:
            r = item['row']
            words = live.words(r)
            need('INVALID' not in words[:3],'unknown controls')
            sources[r['init'],route(words),r['fault'],words[2]].append(
                (kind,r['key'],{r['goal']:r['physical']},r['online']['decisions']))
    for j,b in zip(spec['jobs'],alternate,strict=True):
        g = route(j['source']['tools'])
        suffix = 'RETRY' if j['action']=='direct' else 'RETRACT'
        sources[j['source']['init'],g,True,suffix].append(('fork',j['key'],b['primary']['outcomes'],None))
    for (i,g),r in room.FIXED.items():
        sources[i,g,False,'RETRACT'].append(('skill',r['key'],{g:r['physical']},None))
    return dict(sources)


def roster():
    sources = prior()
    tasks = []
    for i,g in room.pc.PLAN:
        for fault in (False,True):
            for word in ('RETRACT','RETRY'):
                k = i,g,fault,word
                refs = sources.get(k,[])
                opposite = 'RETRY' if word=='RETRACT' else 'RETRACT'
                start = refs or sources[i,g,fault,opposite]
                kind,folder,labels,_ = start[0]
                sample = next(iter(labels.values()))
                prefix = next(p['prefixes'] for w in ('RETRACT','RETRY')
                    for _,_,out,_ in sources.get((i,g,fault,w),[]) for p in out.values() if 'prefixes' in p)
                for _,_,outcomes,_ in refs:
                    for p in outcomes.values():
                        need((p['commands'],p['states'])==(sample['commands'],sample['states']),
                             'one route has contradictory evidence')
                        if 'prefixes' in p:
                            need(prefix==p['prefixes'],'inconsistent parent history')
                key = sha(encode([VERSION,room.PROTOCOL,skill.PIN,room.ESTIMATES[i]['prediction'],
                                  skill.SCENE.start(i)['start_id'],g,fault,word,280]))
                tasks.append(dict(key=key,init=i,route=g,fault=fault,tools=tools(g),suffix=word,
                    prefixes=prefix,tape=dict(kind=kind,folder=folder,sha256=sample.get('requested',sample['commands'])),
                    existing=bool(refs),known=[sample['commands'],sample['states']] if refs else None,
                    bindings=[[kind,folder,sorted(out)] for kind,folder,out,_ in refs]))
    need(len(tasks)==len({t['key'] for t in tasks})==80 and sum(len(t['bindings']) for t in tasks)==90,
         'incomplete evidence or repeated key')
    return dict(version=VERSION,paths=PATHS,branches=BRANCHES,goals=list(GOALS),jobs=tasks)


def checked():
    doc = roster()
    need(encode(doc)+b'\n'==skill.raw(HERE/'freeze.json'),'unregistered paths')
    return doc


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--freeze',action='store_true')
    if ap.parse_args().freeze:
        write(HERE/'freeze.json',roster())
    document = checked()
    print('roster',sha(encode(document)+b'\n'))
    print('paths',Counter((j['existing'],j['fault'],j['suffix']) for j in document['jobs']))
    print('sources',Counter(j['tape']['kind'] for j in document['jobs']))
