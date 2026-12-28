"""Reconstruct the registered two-by-two live control; never replace the old direct recording."""
from __future__ import annotations

from functools import lru_cache
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-182-atlas-molmo-workspaces'))
import plan182 as ref
from plan182 import bank, encode, need, read, save, sha
import vla_diag_rua_live_handoff as live

PARENT = 'cbe7da25591bdacbe277cc078f6f452434f0b0f82f1445c82da52c9afba5539c'
CARD = 'b2dad1954c536fcce5068d60ef0bf90070c3373d3ab05e89d27e3f153a0d9618'


@lru_cache(None)
def native():
    plan,requests,_,pin = ref.locked()
    card = read(ref.HERE/'card.json')
    need(pin==PARENT and sha(encode(card)+b'\n')==CARD and card['complete'] and card['plan']==pin and
         card['profile']==ref.PROFILE and plan['horizon']==10,'unregistered source')
    selected,seen = [],dict.fromkeys(bank.ARENAS,0)
    for i,s in enumerate(plan['starts']):
        workspace = bank.SCENES[s['scene']].arena
        if seen[workspace]<2:
            selected.extend(6*i+j for j in range(4))
            seen[workspace] += 1
    need(set(seen.values())=={2} and len(set(selected))==32,'missing starts')
    rows = {}
    for shard in range(-1,8):
        ids = ref.slots(shard)
        if set(ids).isdisjoint(selected):
            continue
        docs = (read(ref.HERE/'pilot.json') if shard==-1 else
                json.loads(gzip.decompress((ref.HERE/f'shard{shard}.json.gz').read_bytes())))
        need(sha(encode(docs))==card['bindings'][str(shard)],'source partition drift')
        for i,d in zip(ids,docs,strict=True):
            if i in selected:
                ref.check(i,d)
                need(i not in rows and requests[i][0]==d['result']['key'],'duplicate or incorrect source')
                rows[i] = d['result']
    return [(i,rows[i]) for i in selected]


def schedule():
    jobs = []
    for j,(i,row) in enumerate(native()):
        trial,budget,_,pair,parent = ref.branch(i)
        need(budget==280 and row['key']==parent,'incorrect request')
        for shift in range(4):
            path,cut = live.ARMS[(j+shift)%4]
            design = dict(protocol=live.PROTOCOL,native=parent,profile=ref.PROFILE,wall_ns=live.WALL_NS,
                          path=path,cut=cut,ticks=budget,chunk=10)
            jobs.append(dict(group=j,source=i,scene=trial.scene_id,goal=trial.goal,start=pair['start_id'],
                             witness=sha(encode(pair)),reference=row['replay'],key=sha(encode(design)),**design))
    keys = {job['key'] for job in jobs}
    need(len(keys)==128 and keys.isdisjoint(dict(ref.locked()[1])) and
         all(sum(j['path']==path and j['cut']==cut for j in jobs)==32 for path,cut in live.ARMS),'overlap')
    return dict(parent=PARENT,reference=CARD,jobs=jobs)


@lru_cache(None)
def locked():
    plan = read(HERE/'plan.json')
    need(encode(plan)==encode(schedule()),'unbound live cohort')
    return plan['jobs'],sha(encode(plan))


def slots(s):
    need(type(s) is int and -1<=s<8,'unknown shard')
    return [4*g+j for g in ([0] if s<0 else range(1+s,32,8)) for j in range(4)]


def ticket(i):
    jobs,pin = locked()
    need(type(i) is int and 0<=i<len(jobs),'unauthorized job')
    return dict(slot=i,roster=pin,key=jobs[i]['key'])


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        save(HERE/'plan.json',schedule())
    print(locked()[1],len(locked()[0]),'new arms;',len(native()),'native references')
