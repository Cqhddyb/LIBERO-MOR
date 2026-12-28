"""Count only physically witnessed assignments. Missing evidence never becomes a failure."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path

import run189 as r
from run189 import HERE, encode, g, need, read, save, sha, w

PILOT = '03837c564d7b61a8e36b8ee93783aa7cc0b0931b7752e78713579add406a5a88'
PHASES = ('both_gripped','both_lifted','both_carried','both_supported','strict','witnessed')


def load():
    early = read(HERE/'pilot.json')
    need(len(early)==8 and sha(encode(early))==PILOT,'pilot drift')
    path = HERE/'rest.json.gz'
    if not path.exists():
        return early
    raw = gzip.decompress(path.read_bytes())
    rest = json.loads(raw)
    need(len(rest)==172 and encode(rest)+b'\n'==raw,'corrupt or incomplete remainder')
    return early+rest


def analyze(rows):
    jobs,pin = r.locked()
    need(len(rows) in (8,180),'incomplete shard')
    scores = [r.inspect(i,d) for i,d in enumerate(rows)]
    doc = dict(schema='atlas-low-witness-card-v1',plan=pin,pilot=sha(encode(rows[:8])),
               registered=180,verified=len(rows),privileged=True,policy_trials=0,summary=None)
    if len(rows)<len(jobs):
        return doc
    counts = defaultdict(Counter)
    phases = Counter()
    eligible = []
    supported = set()
    full = set()
    for j,score in zip(jobs,scores,strict=True):
        s = g.scene(j['slot'])
        cell = s.arena+'--'+s.receiver
        counts[cell].update(score)
        counts['total'].update(score)
        phases[next((k for k in PHASES if not score[k]),'complete')] += 1
        if score['witnessed']:
            supported.add(j['semantic'])
    for i in range(0,len(rows),2):
        a,b = jobs[i:i+2]
        need(a['slot']==b['slot'] and a['goal']!=b['goal'] and a['start']==b['start'],'unmatched assignments')
        s = g.scene(a['slot'])
        n = scores[i]['witnessed']+scores[i+1]['witnessed']
        for k in ('total',s.arena+'--'+s.receiver):
            counts[k].update(starts=1,both=int(n==2),one=int(n==1),none=int(n==0))
        if n==2:
            eligible.append(a['slot'])
            full.update((a['semantic'],b['semantic']))
    paired = {(w,d):{(g.scene(i).a,g.scene(i).b) for i in eligible if
                     (g.scene(i).arena,g.scene(i).receiver)==(w,d)} for w in g.p.TABLES for d in g.p.ALT}
    shared = {d:len(paired['coffee_table',d]&paired['floor',d]) for d in g.p.ALT}
    doc.update(remainder=sha(encode(rows[8:])),summary=dict(counts=dict(counts),first_missing_criterion=phases,
               witnessed_semantics=len(supported),paired_semantics=len(full),eligible_slots=eligible,
               workspace_pairs_by_receiver=shared,object_pairs_in_all_cells=len(set.intersection(*paired.values())),
               control_ticks=len(rows)*w.STEPS,replay_ticks=len(rows)*w.STEPS))
    return doc


def export(folder,rows,doc):
    folder.mkdir(parents=True)
    for i in range(0,180,2):
        a,b = r.job(i),r.job(i+1)
        if a['slot'] in doc['summary']['eligible_slots']:
            save(folder/f"{a['slot']:03d}.json",dict(scene=a['scene'],start=a['start'],slot=a['slot'],
                 controller=r.VERSION,privileged=True,policy_trials=0,admission=r.source.EGL,
                 proof={a['goal']:rows[i]['replay'],b['goal']:rows[i+1]['replay']}))


def check(write=False,out=None):
    rows = load()
    doc = analyze(rows)
    f = HERE/'card.json'
    if doc['summary'] is None:
        need(not write and not out and not f.exists(),'full ledger required')
        return doc
    if write:
        save(f,doc)
    need(encode(doc)==encode(read(f)),'summary changed')
    if out:
        export(out,rows,doc)
    return doc


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true')
    ap.add_argument('--out',type=Path)
    doc = check(**vars(ap.parse_args()))
    print(sha(encode(doc)),doc['verified'],'verified controls; policy trials:',doc['policy_trials'])
    if doc['summary'] is None:
        raise SystemExit(2)
    print(json.dumps(doc['summary'],indent=2))
