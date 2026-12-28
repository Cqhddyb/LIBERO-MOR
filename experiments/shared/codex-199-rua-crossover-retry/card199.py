"""Recount all three physical consequences before looking at supervisor choices."""
import argparse
import gzip
import json
from pathlib import Path

import plan199 as p
from plan199 import HERE, anchor, encode, need, old, read, save, sha
import vla_diag_rua_crossover as api

PLAN = '5632f09c19a12f17253de6b8213a9dbc55812b66820083ea09103bf4034148c0'
PILOT = '5714b3f0356fd02697a2910dce57856709848cd383963b28b35af6332a4fc843'
EXTERNAL = '000b878a920d4438bba5bd382486bab6be00a090f56568bf3f3455b2f96bf49b'
NAMES = dict(a='tbd',b='molmo')


def registration():
    roster,pin = p.locked()
    need(pin==PLAN,'not the precommitted crossover')
    policies = dict(a=dict(profile=p.PROFILE,chunk=p.CHUNK),b=dict(profile=old.molmo.PROFILE,chunk=10))
    anchors = []
    for job in roster['jobs']:
        i = job['index']
        m = anchor(i)[1]
        source = 'a' if m['source']=='tbd' else 'b'
        prev = old.locked()[0]['jobs']
        anchors.append(dict(parent=m['receipt'],source=source,prefix=m['prefix'],first_input=job['first_input'],
                            hold=prev[2*i]['key'],a=job['key'],b=prev[2*i+1]['key']))
    return dict(schema=api.VERSION,policies=policies,anchors=anchors)


def load():
    parts = {-1:read(HERE/'pilot.json')}
    need(sha(encode(parts[-1]))==PILOT,'unbound pilot')
    paths = {HERE/f'shard{s}.json.gz':s for s in range(p.SHARDS)}
    need(set(HERE.glob('shard*.json.gz'))<=paths.keys(),'foreign shard')
    for f,s in paths.items():
        if f.exists():
            raw = gzip.decompress(f.read_bytes())
            parts[s] = json.loads(raw)
            need(encode(parts[s])+b'\n'==raw,'noncanonical receipts')
    return parts


def pack(i,d):
    job,m = anchor(i)
    flags = p.check(i,d)
    rows = []
    for side,index in [('hold',2*i),('b',2*i+1)]:
        doc = p.previous()[index]
        row,_ = p.card.pack(index,doc)
        row['arm'] = side
        row.pop('side')
        row['first_input'] = doc['wire']['queries'][0]['input'] if side=='b' else None
        need(row['motion']==job['hold' if side=='hold' else 'molmo'],'wrong matched motion')
        rows.append(row)
    x = d['physical']
    term = x['process']['terminal']
    q = d['wire']['queries']
    rows.append(dict(key=job['key'],parent=m['receipt'],prefix=d['prefix'],arm='a',motion=d['replay'],
                     tick=280,hz=20,horizon=term['horizon'],first_input=q[0]['input'],calls=len(q),skill=p.PROFILE,
                     contact=bool(term['terminal_contact_steps']),window=x['endpoint']['window'][p.images.p.ATOMS.index(m['goal'])]))
    return rows,flags


def groups():
    ms = [anchor(j['index'])[1] for j in p.locked()[0]['jobs']]
    return {name:[m['receipt'] for m in ms if name in ('all',m['source'],m['label'],m['source']+'_'+m['label']) or
                  (name=='matched_origin' and m['matched_origin'])] for name in
            ('all','matched_origin','tbd','molmo','positive','negative','tbd_positive','molmo_positive',
             'tbd_negative','molmo_negative')}


def score(out,choices=None):
    need(set(groups()['all'])==out.keys() and (choices is None or choices.keys()==out.keys()),'wrong population')
    return {name:api.score({k:out[k] for k in ids},None if choices is None else {k:choices[k] for k in ids})
            for name,ids in groups().items()}


def collect(parts):
    reg = registration()
    pin,_ = api.register(reg)
    need(pin==EXTERNAL and -1 in parts and sha(encode(parts[-1]))==PILOT,'changed external roster or pilot')
    raw,ledger,rows,flags = {},{},{},{}
    for s,ds in sorted(parts.items()):
        for i,d in zip(p.slots(s),ds,strict=True):
            need(i not in raw,'repeated state')
            raw[i] = d
            rows[i],flags[i] = pack(i,d)
            ledger[str(i)] = d['replay']
    need(len(set(ledger.values()))==len(ledger),'repeated new motion')
    report = dict(schema='three-way-physical-sensitivity-v1',roster=PLAN,previous=p.AUDIT,external=pin,
                  controllers=NAMES,excluded_returns=[42,43],full_48_score=None,ledger=ledger,
                  bindings={str(k):sha(encode(ds)) for k,ds in parts.items()},
                  pending=sorted({j['index'] for j in p.locked()[0]['jobs']}-raw.keys()),paired=None)
    if report['pending']:
        return report,None
    prev = p.prior.check()
    need(sha(encode(prev))==p.AUDIT,'changed original screening')
    evidence = [r for i in sorted(rows) for r in rows[i]]
    out = api.results(reg,pin,evidence)
    for i in raw:
        k = anchor(i)[1]['receipt']
        expected = prev['sensitivity']['by_return'][k]
        for arm,v in [('hold',expected['hold']),('a',flags[i]),('b',expected['retry'])]:
            need(all(out[k][arm][metric] is v[metric] for metric in api.METRICS),'disagreement with evaluator')
    clocks = {}
    for arm in api.ARMS:
        receipts = [raw[i] if arm=='a' else p.previous()[2*i+int(arm=='b')] for i in sorted(raw)]
        # Two CPU holds from 196 have no comparable online clock; keep their physical outcomes.
        cs = [d['clock']['full'] for d in receipts if 'clock' in d]
        need(len(cs)==(44 if arm=='hold' else 46),'clock coverage drift')
        clocks[arm] = dict(n=len(cs),**{k:sum(x[k] for x in cs)
                         for k in ('ticks','sim_s','wall_s','blocked_s','complete_calls')})
    report['paired'] = dict(returns=len(out),requests=len(out)//2,starts=len({anchor(i)[1]['reset'] for i in raw}),
                            evidence=api.digest(evidence),by_return=out,scores=score(out),recorded_clocks=clocks)
    return report,(reg,evidence)


def check(write=False,export=None):
    doc,data = collect(load())
    target = HERE/'card.json'
    if data is None:
        need(not write and export is None and not target.exists(),'incomplete panel')
        return doc
    if write:
        save(target,doc)
    need(encode(doc)==encode(read(target)),'physical audit changed')
    if export is not None:
        export.mkdir(parents=True)
        save(export/'plan.json',data[0])
        save(export/'branches.json',data[1])
    return doc


def display(doc):
    print('199 | excluded returns',doc['excluded_returns'],'| remaining',len(doc['pending']))
    if doc['pending']:
        return
    for name in ('all','matched_origin','positive','negative','tbd','molmo'):
        row = doc['paired']['scores'][name]
        strict = row['strict']
        print(name,'n',row['returns'],'| strict hold / same / switch / TBD / Molmo',
              [strict['policies'][k]['successes'] for k in ('hold','same','switch','a','b')],
              '| disagreements',strict['disagreements'],'| attainable',strict['oracle'])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export',type=Path)
    ap.add_argument('--write',action='store_true')
    doc = check(**vars(ap.parse_args()))
    print(sha(encode(doc)))
    display(doc)
