"""Compare matched writer paths, then compare replan times within each writer path."""
from __future__ import annotations

import argparse
import gzip
import json
import math
from pathlib import Path

import check188 as verifier
from check188 import p, live, encode, need, sha
from vla_diag_rua_writer_check import compare_writers

HERE = p.HERE
EVENTS = ('strict','tolerant','first_pass','other_run3','grasp','ever_strict','regrasp','extra_close')


def load():
    rows = {-1:p.read(HERE/'pilot.json')}
    for file in HERE.glob('shard*.json.gz'):
        i = int(file.name[5:-8])
        need(i in range(8) and file.name==f'shard{i}.json.gz','unregistered file')
        raw = gzip.decompress(file.read_bytes())
        rows[i] = json.loads(raw)
        need(encode(rows[i])+b'\n'==raw,'noncanonical shard')
    return rows


def transitions(a,b):
    need(len(a)==len(b),'incomplete comparisons')
    return {k:dict(zip(('neither','gain','loss','both'),[sum(2*int(left[k])+int(right[k])==n
            for left,right in zip(a,b,strict=True)) for n in range(4)],strict=True)) for k in EVENTS}


def aggregate(arm):
    docs,flags = zip(*arm,strict=True)
    wires = [r['wire'] for r in docs]
    times = [d['clock']['full'] for d in docs]
    ticks = sum(w['acknowledged'] for w in wires)
    requests = sum(len(w['queries']) for w in wires)
    return dict(n=len(arm),events={k:sum(f[k] for f in flags) for k in EVENTS},ticks=ticks,requests=requests,
                discarded_commands=10*requests-ticks,returned=sum(w['returned'] for w in wires),
                actionable=sum(w['actionable'] for w in wires),confirmed_host_s=sum(w['elapsed_ns'] for w in wires)/1e9,
                **{k:math.fsum(row[k] for row in times) for k in ('wall_s','sim_s','blocked_s','wall_minus_sim_s')})


def summarize(groups):
    matched = []
    arms = {k:[] for k in live.ARMS}
    for idx,docs in groups:
        truth = verifier.pairs(idx,docs)
        matched.append(truth)
        for i,r in enumerate(docs,4*idx):
            w = r['wire']
            arms[w['path'],w['cut']].append((r,verifier.check(i,r)))
    out = {path+str(cut):aggregate(rows) for (path,cut),rows in arms.items()}
    agree = {k:{v:sum(r[k][v] for r in matched) for v in matched[0][k]} for k in matched[0]}
    by_writer,by_cut = {},{}
    for cut in (140,145):
        a,b = arms['DD',cut],arms['SD',cut]
        wire = [compare_writers(x[0]['wire'],y[0]['wire']) for x,y in zip(a,b,strict=True)]
        by_writer[str(cut)] = dict(compared_queries=sum(r['queries'] for r in wire),
            differences={key:sum(len(r['frames_with_differences'][key]) for r in wire) for key in ('packet','output','sent')},
            identical_tapes=sum(r['identical_commands'] for r in wire),
            events=transitions([x[1] for x in a],[x[1] for x in b]))
    for path in ('DD','SD'):
        a,b = arms[path,140],arms[path,145]
        by_cut[path] = dict(changed_tapes=sum(x['wire']['commands']!=y['wire']['commands']
                                    for (x,_),(y,_) in zip(a,b,strict=True)),
                            changed_states=sum(x['physical']['states_sha256']!=y['physical']['states_sha256']
                                    for (x,_),(y,_) in zip(a,b,strict=True)),
                            events=transitions([x[1] for x in a],[x[1] for x in b]))
    return dict(requests=len(groups),arms=out,matches=agree,writer_DD_to_SD=by_writer,boundary_140_to_145=by_cut)


def recount(parts):
    jobs,pin = p.locked()
    need(-1 in parts,'missing pilot')
    groups = {}
    for shard,rows in parts.items():
        slots = p.slots(shard)
        need(len(rows)==len(slots),'truncated shard')
        for pos in range(0,len(rows),4):
            idx = slots[pos]//4
            need(idx not in groups,'repeated request')
            group = rows[pos:pos+4]
            verifier.pairs(idx,group)
            groups[idx] = group
    missing = sorted(set(range(32))-groups.keys())
    result = dict(protocol=live.PROTOCOL,roster=pin,policy=ref_identity(),bindings={str(k):sha(encode(v)) for k,v in parts.items()},
                  expected=len(jobs),verified=4*len(groups),missing_groups=missing,scores=None)
    if not missing:
        panels = {'all':list(sorted(groups.items()))}
        for room in p.bank.ARENAS:
            panels[room] = [(i,g) for i,g in panels['all'] if jobs[4*i]['scene'].split('--')[0]==room]
            need(len(panels[room])==8,'bad workspace coverage')
        result['scores'] = {k:summarize(v) for k,v in panels.items()}
    return result


def ref_identity():
    plan = p.ref.locked()[0]
    return dict(**plan['identity'],profile=p.ref.PROFILE)


def check(write=False,export=None):
    parts = load()
    doc = recount(parts)
    card = HERE/'card.json'
    if doc['missing_groups']:
        need(not card.exists() and not write and export is None,'withhold incomplete scores')
        return doc
    if write:
        p.save(card,doc)
    need(encode(doc)==encode(p.read(card)),'card drift')
    if export:
        export.mkdir(parents=True)
        for docs in parts.values():
            for r in docs:
                w = r['wire']
                group = r['ticket']['slot']//4
                p.save(export/f"{group:02d}-{w['cut']}-{w['path']}.json",w)
    return doc


def display(doc):
    print('188 | live learned writer control | verified',doc['verified'],'/',doc['expected'])
    if doc['scores'] is None:
        print('Incomplete; no aggregate estimates')
        return
    a = doc['scores']['all']
    for key,r in a['arms'].items():
        print(key,'| n',r['n'],'| calls',r['requests'],'| returned',r['returned'],
              '| strict',r['events']['strict'],'| tolerant',r['events']['tolerant'],
              '| wall / blocked s',round(r['wall_s'],3),round(r['blocked_s'],3))
    for cut in ('140','145'):
        print(cut,'| equal physics',a['matches'][cut]['physical'],'| writer differences',
              a['writer_DD_to_SD'][cut]['differences'])
    print('DD 140 to 145 | strict',a['boundary_140_to_145']['DD']['events']['strict'])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true')
    ap.add_argument('--export',type=Path)
    report = check(**vars(ap.parse_args()))
    display(report)
    if report['scores'] is None:
        raise SystemExit(2)
