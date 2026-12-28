"""Score complete fork evidence at hand-back. Python 3.10+, standard library only.

Inputs are host records, not an untrusted policy's claims. No branch can change the
handover, request or budget. This tool does not verify images or replay simulation.
"""
import argparse
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path

VERSION = 'rua-retry-value-v1'
SIDES = ('hold','retry')
METRICS = ('strict','supported')


def need(ok,why):
    if not ok:
        raise ValueError(why)


def digest(x):
    return sha256(json.dumps(x,allow_nan=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def pin(x):
    return type(x) is str and len(x)==64 and all(c in '0123456789abcdef' for c in x)


def unique(pairs):
    need(len(pairs)==len(dict(pairs)),'duplicate field')
    return dict(pairs)


def read(f):
    return json.loads(f.read_bytes(),object_pairs_hook=unique)


def register(doc):
    need(type(doc) is dict and set(doc)=={'schema','skill','anchors'} and doc['schema']==VERSION and
         pin(doc['skill']) and type(doc['anchors']) is list and doc['anchors'],'incomplete panel')
    by_key,history,parents = {},set(),set()
    for a in doc['anchors']:
        need(type(a) is dict and set(a)=={'parent','prefix',*SIDES} and pin(a['parent']) and
             a['parent'] not in parents and type(a['prefix']) is dict and
             set(a['prefix'])=={'commands','states','end'} and all(map(pin,a['prefix'].values())),
             'reused parent or incomplete history')
        key = digest(a['prefix'])
        need(key not in history,'duplicate history')
        history.add(key)
        parents.add(a['parent'])
        for side in SIDES:
            need(pin(a[side]) and a[side] not in by_key,'reused branch')
            by_key[a[side]] = a,side
    need(parents.isdisjoint(by_key),'parent is not a continuation')
    return digest(doc),by_key


def results(plan,expected,records):
    marker,keys = register(plan)
    need(marker==expected and type(records) is list and len(records)==len(keys),'changed or incomplete roster')
    seen = {a['parent'] for a in plan['anchors']}
    out = {k:{} for k in seen}
    for row in records:
        need(type(row) is dict and set(row)=={'key','parent','prefix','motion','side','tick','hz','horizon',
             'window','contact','calls','skill'} and pin(row['key']) and row['key'] in keys,'unknown branch')
        a,side = keys[row['key']]
        need(a['parent']==row['parent'] and a['prefix']==row['prefix'] and side==row['side'] and
             side not in out[a['parent']] and pin(row['motion']) and row['motion'] not in seen,
             'changed hand-back, duplicate receipt or branch')
        seen.add(row['motion'])
        costs = (row['tick'],row['hz'],row['horizon'],row['calls'])
        need(all(type(x) is int for x in costs) and costs==(280,20,560,28 if side=='retry' else 0) and
             row['skill']==(plan['skill'] if side=='retry' else None),'different skill, policy calls or clock')
        w = row['window']
        need(type(w) is str and len(w)==10 and set(w)<=set('0123') and type(row['contact']) is bool,
             'incomplete terminal window')
        ok = set(w)<=set('13') and not row['contact']
        out[a['parent']][side] = dict(strict=ok,supported=ok and w=='3'*10)
    return out


def score(out,choices=None):
    """Project one decision per verified prefix. Uncertain decisions cannot be silently repaired."""
    need(out and all(set(item)==set(SIDES) and all(set(flags)==set(METRICS) and
         all(type(v) is bool for v in flags.values()) and (not flags['supported'] or flags['strict'])
         for flags in item.values()) for item in out.values()),'missing or inconsistent branch')
    n = len(out)
    if choices is not None:
        need(type(choices) is dict and choices.keys()==out.keys() and all(c in SIDES for c in choices.values()),
             'unresolved or unexpected decision')
    def count(metric):
        delta,base = {},0
        for key,pair in out.items():
            h,r = [pair[k][metric] for k in SIDES]
            base += h
            delta[key] = int(r)-int(h)
        plus = sum(v==1 for v in delta.values())
        minus = sum(v==-1 for v in delta.values())
        total = base+plus-minus
        doc = dict(both=base-minus,only_hold=minus,only_retry=plus,neither=n-base-plus,
                   always_hold=base,always_retry=total,oracle=base+plus)
        if choices is not None:
            attempted = [delta[x] for x in out if choices[x]=='retry']
            k = len(attempted)
            average = Fraction(base*n+k*(plus-minus),n)
            doc['projection'] = dict(retries=k,skill_calls=k*28,successes=base+sum(attempted),
                gains=attempted.count(1),costs=attempted.count(-1),missed_gains=plus-attempted.count(1),
                same_count_min=base+sum(sorted(delta.values())[:k]),
                same_count_max=base+sum(sorted(delta.values(),reverse=True)[:k]),
                same_count_uniform=dict(numerator=average.numerator,denominator=average.denominator))
        return doc
    return dict(returns=n,**{m:count(m) for m in METRICS})


def demo(folder):
    folder.mkdir(parents=True)
    plan = dict(schema=VERSION,skill=digest('demo policy'),anchors=[])
    records,choices = [],{}
    for j,pair in enumerate(((True,False),(False,True),(True,True),(False,False))):
        h = digest(['parent',j])
        prefix = {k:digest([k,j]) for k in ('commands','states','end')}
        a = dict(parent=h,prefix=prefix)
        plan['anchors'].append(a)
        choices[h] = 'retry' if j in (0,1) else 'hold'
        for side,ok in zip(SIDES,pair,strict=True):
            a[side] = digest(['ticket',j,side])
            records.append(dict(key=a[side],parent=h,side=side,prefix=prefix,motion=digest(['motion',j,side]),
                         tick=280,hz=20,horizon=560,calls=28 if side=='retry' else 0,
                         skill=plan['skill'] if side=='retry' else None,window=('3' if ok else '0')*10,contact=False))
    for name,value in [('plan',plan),('branches',records),('choices',choices)]:
        with (folder/(name+'.json')).open('x',encoding='utf-8') as f:
            json.dump(value,f,sort_keys=True,indent=2)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('mode',choices=('demo','freeze','score'))
    ap.add_argument('folder',type=Path)
    ap.add_argument('--pin')
    ap.add_argument('--choices',type=Path)
    a = ap.parse_args()
    if a.mode=='demo':
        demo(a.folder)
    plan = read(a.folder/'plan.json')
    if a.mode!='score':
        print(register(plan)[0])
        return
    records = read(a.folder/'branches.json')
    out = results(plan,a.pin,records)
    choices = read(a.choices) if a.choices else None
    print(json.dumps(dict(plan=a.pin,evidence=digest(sorted(records,key=lambda r:r['key'])),
                          decisions=digest(choices) if choices else None,summary=score(out,choices)),indent=2))


if __name__=='__main__':
    main()
