"""Audit the public reset and camera records without a simulator. Never infer policy coverage."""
from __future__ import annotations

import argparse
from collections import Counter
from functools import lru_cache
import gzip
import json
from pathlib import Path

import gate187 as g
from gate187 import HERE, encode, need, read, save, sha

CPU = '18b936b1a0aa295ae983121bbc63f878f4bb9da3762a49fe5954c3a2aed36190'
EGL = '846651bda254518fe25892c9ff6b4da433aab6b41ed5014de024f2b37107c9ec'
FIRST = 'fe89b0e542d21fa6c15cbbe31815e0f897272f8e63d9ed22a20008d2fc3a6488'


def load(name,pin,parent=None):
    raw = gzip.decompress((HERE/(name+'.json.gz')).read_bytes())
    doc = json.loads(raw)
    need(sha(encode(doc))==pin and encode(g.panel(doc['rows'],False,parent))+b'\n'==raw,'panel mismatch')
    early = [r for r in doc['rows'] if r['slot']<4]
    pilot = g.panel(early,True,g.panel(parent['rows'][:4]) if parent else None)
    need(encode(read(HERE/(name+'_pilot.json')))==encode(pilot),'pilot mismatch')
    return doc


@lru_cache(None)
def evidence():
    cpu = load('cpu',CPU)
    egl = load('egl',EGL,cpu)
    first = [r for r in egl['rows'] if r['slot'] in g.slots(0)]
    need(sha(encode(first))==FIRST and first==read(HERE/'egl_first_shard.json'),'first render changed')
    return cpu,egl


def summary():
    cpu,egl = evidence()
    groups = {}
    pairs = {}
    for s in g.p.TABLES:
        for dest in g.p.ALT:
            ids = [i for i in range(180) if (g.scene(i).arena,g.scene(i).receiver)==(s,dest)]
            valid = [i for i in ids if i in egl['passed']]
            groups[s+'--'+dest] = dict(candidates=len(ids),cpu=sum(i in cpu['passed'] for i in ids),egl=len(valid))
            pairs[s,dest] = {(g.scene(i).a,g.scene(i).b) for i in valid}
    accepted = [g.scene(i) for i in egl['passed']]
    labels = {s.detail(goal)['semantic_id'] for s in accepted for goal in g.BRANCHES}
    return dict(schema='atlas-low-handover-summary-v1',plan=g.PLAN,cpu=CPU,egl=EGL,groups=groups,
                cpu_exclusions=Counter(v for flags in cpu['rejected'].values() for v in flags),
                egl_exclusions=Counter(v for flags in egl['rejected'].values() for v in flags),
                matched_by_receiver={r:len(pairs['coffee_table',r]&pairs['floor',r]) for r in g.p.ALT},
                common_object_pairs_across_four=len(set.intersection(*pairs.values())),
                admitted_starts=len(accepted),verified_reset_branches=2*len(accepted),
                min_pixels=min(min(b['pixels'][:4]) for r in egl['rows'] for b in r['branches']),
                verified_reset_semantics=len(labels),novel_semantics=0,policy_trials=0)


def export(folder):
    cpu,egl = evidence()
    folder.mkdir(parents=True)
    for r in egl['rows']:
        k = r['slot']
        if k not in egl['passed']:
            continue
        s = g.scene(k)
        save(folder/f'{k:03d}.json',dict(scene=s.id,start=s.start(0),cpu=cpu['rows'][k],egl=r,
                                       verified_goals=list(g.BRANCHES),policy_trials=0))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export',type=Path)
    ap.add_argument('--write',action='store_true')
    a = ap.parse_args()
    doc = summary()
    if a.write:
        save(HERE/'card.json',doc)
    need(encode(read(HERE/'card.json'))==encode(doc),'summary drift')
    if a.export:
        export(a.export)
    print(sha(encode(doc)),json.dumps(doc,indent=2))
