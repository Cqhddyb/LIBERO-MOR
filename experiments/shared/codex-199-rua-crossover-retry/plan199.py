"""One new physical key per qualified return. Keep the original return IDs, including gaps."""
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-197-rua-reoffer-at-return'))
import screened197 as prior
from screened197 import card, encode, need, p as old, read, save, sha
from plan197 import host, images, task

AUDIT = 'c180bde42501781df30e3cef7e4a68a86422375d0b5c537fa03229321f024358'
CHUNK = 12
SHARDS = 8
PROFILE = images.p.tbd.RESPONSE


@lru_cache(None)
def previous():
    doc = read(old.HERE/'screened.json')
    need(sha(encode(doc))==AUDIT and not doc['pending'] and doc['full_score'] is None and
         doc['omitted_slots']==list(prior.OMIT)==[84,85,86,87] and doc['quarantine']==[84],
         'not the original complete-pair sensitivity audit')
    parts = prior.load()
    need({str(s):sha(encode(rows)) for s,rows in parts.items()}==doc['bindings'],'missing physical records')
    rows = {i:d for s,ds in parts.items() for i,d in zip(old.slots(s),ds,strict=True) if i not in prior.OMIT}
    for i,j in enumerate(old.locked()[0]['jobs']):
        if j['reuse'] is not None:
            need(i not in rows,'duplicate physical hold')
            rows[i] = old.existing()[j['reuse']]
    need(len(rows)==92,'unpaired returns')
    for i,d in rows.items():
        row,flags = card.pack(i,d)
        need(doc['ledger'][str(i)]['motion']==row['motion'] and
             doc['sensitivity']['by_return'][row['parent']][row['side']]==flags,'changed original verdict')
    return rows


def schedule():
    base,pin = old.locked()
    model = images.p.tbd.locked()[0]
    gate = images.p.tbd.base.gate
    need(pin==card.PLAN and model['profile']==PROFILE!=base['profile'] and model['horizon']==CHUNK and
         model['identity']['adapter']==gate.identity(gate.NATIVE),'unregistered retry worker')
    rows = previous()
    jobs = []
    existing = {j['key'] for j in base['jobs']+model['jobs']}
    for i,m in enumerate(base['anchors']):
        if 2*i in prior.OMIT:
            continue
        k = 2*i+1
        key = sha(encode(dict(mode='retry',profile=PROFILE,reset=m['reset'],prefix=m['prefix'],budget=280,
                              chunk=CHUNK,instruction=task(i)[0].prompt)))
        need(key not in existing and m['source']==('tbd','molmo')[i%2],'duplicate or switched controller')
        existing.add(key)
        jobs.append(dict(index=i,branch='retry',key=key,first_input=rows[k]['wire']['queries'][0]['input'],
                         parent=m['receipt'],hold=rows[k-1]['replay'],molmo=rows[k]['replay']))
    need(len(jobs)==46 and len({d['parent'] for d in jobs})==46,'wrong population')
    return dict(schema='rua-crossover-retry-v1',previous=pin,screen=AUDIT,identity=model['identity'],profile=PROFILE,
                chunk=CHUNK,wall_ns=host.base.WALL_NS,excluded=[42,43],jobs=jobs)


@lru_cache(None)
def locked():
    doc = read(HERE/'plan.json')
    need(encode(doc)==encode(schedule()),'crossover roster drift')
    return doc,sha(encode(doc))


def slots(s):
    need(type(s) is int and -1<=s<SHARDS,'unknown shard')
    ids = [d['index'] for d in locked()[0]['jobs']]
    return ids[:2] if s<0 else [i for j,i in enumerate(ids[2:]) if (j//2)%SHARDS==s]


def anchor(i):
    job = next((j for j in locked()[0]['jobs'] if j['index']==i),None)
    need(type(i) is int and job is not None,'excluded or unknown hand-back')
    return job,old.locked()[0]['anchors'][i]


def ticket(i):
    job,_ = anchor(i)
    return dict(roster=locked()[1],slot=i,key=job['key'])


def check(i,d):
    job,m = anchor(i)
    verdict = old.check_receipt(job,m,ticket(i),d,chunk=CHUNK)
    need(d['wire']['queries'][0]['input']==job['first_input'],'unequal initial sensor packet')
    return verdict


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        save(HERE/'plan.json',schedule())
    print(locked()[1],[slots(s) for s in range(-1,SHARDS)])
