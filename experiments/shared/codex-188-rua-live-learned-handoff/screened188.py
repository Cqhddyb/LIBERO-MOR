"""Separate complete-case audit. Never certify an interrupted shard as an all-exclusive run."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import card188 as card
import resume188 as res
from plan188 import HERE, bank, encode, locked, need, read, save, sha, slots, ticket
from check188 import check as validate


def load():
    parts = card.load()
    for shard in res.PRIOR:
        f = HERE/f'interrupted{shard}.json.gz'
        need(shard not in parts,'interrupted shard cannot become a clean shard')
        if f.exists():
            raw = gzip.decompress(f.read_bytes())
            parts[shard] = json.loads(raw)
            need(encode(parts[shard])+b'\n'==raw,'noncanonical collection')
    return parts


def recount(parts):
    jobs,pin = locked()
    need(-1 in parts and sha(encode(parts[-1]))==res.PILOT,'different pilot')
    docs = {}
    dropped = set()
    for shard,rows in parts.items():
        ids = slots(shard)
        need(len(rows)==len(ids),'partial shard')
        for i,d in zip(ids,rows,strict=True):
            need(i not in docs and d['ticket']==ticket(i),'repeated or wrong request')
            if i in res.PRIOR.get(shard,{}):
                need(sha(encode(d))==res.PRIOR[shard][i],'interrupted prefix drift')
            if i in res.EXCLUDED:
                res.quarantined(d)
                need(encode(d)==encode(read(HERE/f'quarantine{i}.json')),'exclusion drift')
                dropped.add(i)
            else:
                validate(i,d)
            docs[i] = d
    omitted = sorted({i//4 for i in dropped})
    doc = dict(schema='live-learned-handoff-complete-case-v1',roster=pin,profile=card.ref_identity(),
               expected=len(jobs),accounted=len(docs),exclusive=len(docs)-len(dropped),
               unresolved=sorted(set(range(len(jobs)))-docs.keys()),quarantined=sorted(dropped),omitted_groups=omitted,
               bindings={str(s):sha(encode(v)) for s,v in parts.items()},all_exclusive=False,paired_arms=None,scores=None)
    if doc['unresolved']:
        return doc
    need(dropped==set(res.EXCLUDED),'missing quarantines')
    groups = [(g,[docs[4*g+i] for i in range(4)]) for g in range(32) if g not in omitted]
    doc['paired_arms'] = 4*len(groups)
    panels = {'all':groups}
    for room in bank.ARENAS:
        panels[room] = [(g,rows) for g,rows in groups if jobs[4*g]['scene'].split('--')[0]==room]
    doc['scores'] = {k:dict(registered=32 if k=='all' else 8,**card.summarize(rows)) for k,rows in panels.items()}
    return doc


def check(write=False,export=None):
    parts = load()
    doc = recount(parts)
    f = HERE/'screened.json'
    if doc['scores'] is None:
        need(not f.exists() and not write and export is None,'incomplete coverage')
        return doc
    if write:
        save(f,doc)
    need(encode(doc)==encode(read(f)),'summary mismatch')
    if export:
        export.mkdir(parents=True)
        for rows in parts.values():
            for d in rows:
                group = d['ticket']['slot']//4
                if group not in doc['omitted_groups']:
                    wire = d['wire']
                    save(export/f"{group:02d}-{wire['cut']}-{wire['path']}.json",wire)
    return doc


def display(doc):
    print('188 | live same-policy control | accounted',doc['accounted'],'/',doc['expected'],
          '| exclusive',doc['exclusive'],'| matched arms',doc['paired_arms'],'| NOT all-exclusive')
    if doc['scores'] is None:
        print('No scores: missing outcomes')
        return
    x = doc['scores']['all']
    for name,r in x['arms'].items():
        print(name,'| matched requests',r['n'],'of',x['registered'],'| calls',r['requests'],
              '| returns',r['returned'],'| strict',r['events']['strict'],'| tolerant',r['events']['tolerant'],
              '| wall / waiting s',round(r['wall_s'],3),round(r['blocked_s'],3))
    for cut in ('140','145'):
        print(cut,'| identical physical receipts',x['matches'][cut]['physical'],
              '| query differences',x['writer_DD_to_SD'][cut]['differences'])
    print('DD at 140 vs 145 | strict',x['boundary_140_to_145']['DD']['events']['strict'])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true')
    ap.add_argument('--export',type=Path)
    d = check(**vars(ap.parse_args()))
    display(d)
    if d['scores'] is None:
        raise SystemExit(2)
