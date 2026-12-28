"""Recount continuation outcomes first. A prior accept/reject answer is not a live retry decision."""
import argparse
from functools import lru_cache
import gzip
import json
from math import fsum
from pathlib import Path

import plan197 as p
from plan197 import HERE, anchor, encode, need, read, save, sha, task
import vla_diag_rua_retry_value as value

PLAN = '2f52bd00f0ef9440ec6b0735936ccc211389a04561ae1b234cd4306b7111f33b'
PILOT = 'b3e0cbfa419289306ad449398f1cd6997729f8347412e378b0a5de0e3beb52c9'
OBSERVER = '6d56974e64dd9ae16168787fd27175a55f5196c40e1d94ad7d9e1ac97d0706ff'


def clock_totals(samples):
    """Keep signed integer counts exact and sum seconds independently of Python's sum implementation."""
    samples = tuple(samples)
    return dict(n=len(samples),ticks=sum(x['ticks'] for x in samples),
                complete_calls=sum(x['complete_calls'] for x in samples),
                **{k:fsum(x[k] for x in samples) for k in ('sim_s','wall_s','blocked_s')})


def load():
    pieces = {-1:read(HERE/'pilot.json')}
    paths = {HERE/f'shard{s}.json.gz':s for s in range(p.SHARDS)}
    need(set(HERE.glob('shard*.json.gz'))<=set(paths),'unregistered shard')
    for f,s in paths.items():
        if f.exists():
            raw = gzip.decompress(f.read_bytes())
            pieces[s] = json.loads(raw)
            need(raw==encode(pieces[s])+b'\n','noncanonical receipts')
    return pieces


def registration():
    plan,pin = p.locked()
    need(pin==PLAN,'changed panel')
    anchors = []
    for j,m in enumerate(plan['anchors']):
        anchors.append(dict(parent=m['receipt'],prefix=m['prefix'],
                            **{job['branch']:job['key'] for job in plan['jobs'][2*j:2*j+2]}))
    return dict(schema=value.VERSION,anchors=anchors,skill=plan['profile'])


def pack(i,d):
    job,m = anchor(i)
    side = job['branch']
    if job['reuse'] is None:
        reference = p.check(i,d)
        calls = len(d['wire']['queries'])
    else:
        need(side=='hold' and encode(d)==encode(p.existing()[job['reuse']]) and d['prefix']==m['prefix'],
             'not the same hold')
        reference = p.outcome(d['physical'],m['goal'])
        calls = 0
    x = d['physical']
    window = x['endpoint']['window'][p.images.p.ATOMS.index(m['goal'])]
    row = dict(key=job['key'],parent=m['receipt'],prefix=d['prefix'],motion=d['replay'],side=side,tick=280,hz=20,
               horizon=x['process']['terminal']['horizon'],window=window,
               contact=bool(x['process']['terminal']['terminal_contact_steps']),calls=calls,
               skill=p.molmo.PROFILE if side=='retry' else None)
    return row,reference


@lru_cache(None)
def choices():
    import card192 as original
    need(sha(encode(original.check()))==OBSERVER,'unbound supervisor transcript')
    exam = original.exam
    a,b = original.load()
    spec,qs = exam.frozen()
    replies = exam.transcript(a['rows']+b['rows'],spec['pilot']+spec['rest'])
    out = {}
    for order,first in enumerate(exam.api.WORDS):
        mapping = {}
        for j,m in enumerate(p.locked()[0]['anchors']):
            text = exam.api.prompt(task(j)[0].prompt,order)
            k = exam.api.key(text,m['rgb'])
            need(qs[k]==dict(text=text,rgb=m['rgb']) and replies[k] in exam.api.WORDS,'unresolved observation')
            mapping[m['receipt']] = {'ACCEPT':'hold','REJECT':'retry'}[replies[k]]
        need(len(mapping)==48,'duplicate return')
        out[first.lower()+'_first'] = mapping
    return out


def groups():
    anchors = p.locked()[0]['anchors']
    return {name:[m['receipt'] for m in anchors if name in ('all',m['source'],m['label']) or
                  (name=='matched_origin' and m['matched_origin'])]
            for name in ('all','positive','negative','tbd','molmo','matched_origin')}


def breakdown(out,maps,*,filtered=False):
    need(all(c.keys()==out.keys() for c in maps.values()),'incomplete decisions')
    def select(m,keys):
        return {k:m[k] for k in keys}
    scores = {}
    for name,keys in groups().items():
        if filtered:
            keys = [k for k in keys if k in out]
        data = select(out,keys)
        card = value.score(data)
        projections = {}
        for menu,mapping in maps.items():
            v = value.score(data,select(mapping,keys))
            projections[menu] = {metric:v[metric]['projection'] for metric in value.METRICS}
        scores[name] = dict(card,by_menu=projections)
    return scores

EXTERNAL = 'f48788a27368f9976b7e8555fffae21a4d5612e80d33a9750090b6c60327f232'


def collect(pieces):
    plan = registration()
    need(value.register(plan)[0]==EXTERNAL and -1 in pieces and sha(encode(pieces[-1]))==PILOT and
         encode(read(HERE/'first_hold.json'))==encode(pieces[-1][0]),'wrong external plan or pilot')
    rows,verified = {},{}
    fresh = {}
    for s,ds in pieces.items():
        for i,d in zip(p.slots(s),ds,strict=True):
            need(i not in rows,'duplicate issuance')
            rows[i],verified[i] = pack(i,d)
            fresh[i] = d['clock']['full']
    for i,job in enumerate(p.locked()[0]['jobs']):
        if job['reuse'] is not None:
            need(i not in rows,'reissued hold')
            rows[i],verified[i] = pack(i,p.existing()[job['reuse']])
    need(len({r['motion'] for r in rows.values()})==len(rows),'reused receipt')
    doc = dict(schema='rua-measured-reoffer-v1',registration=PLAN,external=EXTERNAL,observer=OBSERVER,
               bindings={str(k):sha(encode(v)) for k,v in pieces.items()},starts=len({a['reset'] for a in
                      p.locked()[0]['anchors']}),returns=48,reused=len(rows)-len(fresh),new_physical=len(fresh),
               pending=sorted(set(range(96))-rows.keys()),scores=None)
    if doc['pending']:
        return doc,None
    records = [rows[k] for k in range(96)]
    out = value.results(plan,EXTERNAL,records)
    need(all(out[r['parent']][r['side']]==verified[i] for i,r in enumerate(records)),
         'external scorer disagrees on individual outcomes')
    costs = {}
    for side in value.SIDES:
        samples = [fresh[k] for k in sorted(fresh) if rows[k]['side']==side]
        costs[side] = clock_totals(samples)
    menus = choices()
    doc.update(scores=breakdown(out,menus),new_costs=costs,by_return=out,
               evidence=value.digest(sorted(records,key=lambda r:r['key'])),
               decisions={m:value.digest(v) for m,v in menus.items()})
    return doc,(plan,records,menus)


def check(write=False,export=None):
    doc,data = collect(load())
    path = HERE/'card.json'
    if doc['pending']:
        need(not write and export is None and not path.exists(),'cannot present unpaired results')
        return doc
    if write:
        save(path,doc)
    need(encode(read(path))==encode(doc),'changed return evidence or score')
    if export is not None:
        plan,records,menus = data
        export.mkdir(parents=True)
        save(export/'plan.json',plan)
        save(export/'branches.json',records)
        for menu,mapping in menus.items():
            save(export/(menu+'.json'),mapping)
    return doc


def display(doc):
    print('197 | same-return alternatives | new',doc['new_physical'],'| reused',doc['reused'])
    if doc['pending']:
        print('Incomplete; no aggregate. Pending:',len(doc['pending']))
        return
    for group in ('all','positive','negative','matched_origin'):
        x = doc['scores'][group]
        s = x['strict']
        print(group,'| returns',x['returns'],'| strict hold / retry',s['always_hold'],s['always_retry'],
              '| only hold / only retry',s['only_hold'],s['only_retry'],'| oracle',s['oracle'])
    for menu,c in doc['scores']['all']['by_menu'].items():
        v = c['strict']
        print(menu,'| projected (not live) strict',v['successes'],'| retries',v['retries'],
              '| gains / losses',v['gains'],v['costs'])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true')
    ap.add_argument('--export',type=Path)
    result = check(**vars(ap.parse_args()))
    print(sha(encode(result)))
    display(result)
