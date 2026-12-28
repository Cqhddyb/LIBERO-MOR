"""Recount paired starts and camera admissions without loading the simulator."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

import gate224 as gate
from gate224 import HERE, bins, encode, need, p, read, save, sha

PINS = {'cpu_pilot':'f94657db7c143dbe18b519b3ce29511f23775878051735bb9b7327f7d0831b1c',
        'cpu':'f6c700baf8eaaf7cee9dc0b27bf0b353b205068d4518dbfb5ebaa89ff9516902',
        'egl_pilot':'cf5e1a246ef5d39153b6707481c692a36db38dac8d19f5153fe9ae7d60ddd26b'}


def verify(stage):
    need(stage in ('cpu_pilot','cpu','egl_pilot','egl') and stage in PINS, 'unverified stage')
    pilot = stage.endswith('_pilot')
    if pilot:
        doc = read(HERE/(stage+'.json'))
    else:
        raw = gzip.decompress((HERE/(stage+'.json.gz')).read_bytes())
        doc = json.loads(raw)
        need(raw == encode(doc)+b'\n', 'noncanonical receipt')
        early = verify(stage+'_pilot')
        need(early['hardware'] == doc['hardware'] and doc['rows'][:len(early['rows'])] == early['rows'],
             'not the same pilot')
    parent = verify('cpu') if stage.startswith('egl') else None
    need(sha(encode(doc)) == PINS[stage] and
         encode(doc) == encode(gate.panel(doc['rows'],pilot,parent,doc['hardware'])), 'archive mismatch')
    return doc


def recount(doc):
    passed = [gate.scene(i) for i in doc['passed']]
    sets = {k:{s.detail(goal)['semantic_id'] for s in passed if s.arena == k for goal in p.GOALS}
            for k in p.SURFACES}
    matched = set.intersection(*sets.values())
    need(len(set.union(*sets.values())) == doc['semantic_sets'] and len(matched) == doc['both_surfaces']
         and sum(map(len,sets.values())) == doc['requests'] == len(passed)*2, 'task recount')
    return dict(graphs=doc['graphs'], requests=doc['requests'], semantic_sets=doc['semantic_sets'],
                matching_goals=len(matched), matching_entity_pairs=len(matched)//2,
                graphs_by_surface={s:len(v)//2 for s,v in sets.items()},
                reasons=dict(Counter(k for v in doc['rejected'].values() for k in v)))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('stage',choices=tuple(PINS))
    a = ap.parse_args()
    print(recount(verify(a.stage)))
