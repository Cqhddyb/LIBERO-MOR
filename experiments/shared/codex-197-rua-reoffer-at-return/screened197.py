"""A complete-pair sensitivity analysis. No estimate over all 48 returned states."""
import argparse
import gzip
import json
from pathlib import Path

import card197 as card
import resume197 as resume
from card197 import HERE, anchor, encode, need, p, read, save, sha, value

OMIT = (84,85,86,87)


def load():
    parts = card.load()
    need(4 not in parts,'cannot replace interrupted evidence with a fresh shard')
    rows = resume.interrupted()
    f = HERE/'tail4.json.gz'
    if f.exists():
        raw = gzip.decompress(f.read_bytes())
        tail = json.loads(raw)
        need(encode(tail)+b'\n'==raw and len(tail)==3,'incomplete tail')
        rows = rows+tail
    parts[4] = rows
    return parts


def screened_plan():
    reg = card.registration()
    return dict(reg,anchors=[a for i,a in enumerate(reg['anchors']) if 2*i not in OMIT])


def collect(parts):
    source = p.locked()[0]
    plan = card.registration()
    need(value.register(plan)[0]==card.EXTERNAL and -1 in parts and sha(encode(parts[-1]))==card.PILOT and
         encode(parts[-1][0])==encode(read(HERE/'first_hold.json')),'unregistered original panel')
    need(4 in parts and encode(parts[4][:9])==encode(resume.interrupted()) and len(parts[4]) in (9,12),
         'lost or replaced the interrupted prefix')
    records,verified,costs,ledger = {},{},{},{}
    for s,ds in parts.items():
        ids = p.slots(s)
        if s==4:
            ids = ids[:len(ds)]
        for i,d in zip(ids,ds,strict=True):
            need(i not in ledger,'repeated trial')
            if i==84:
                need(d['exclusive_at_end'] is False and sha(encode(d))==resume.EXCLUDED,'quarantine changed')
                status = 'quarantined_device_end'
            else:
                records[i],verified[i] = card.pack(i,d)
                status = 'withheld_pair' if i in OMIT else 'paired'
                costs[i] = d['clock']['full']
            ledger[i] = dict(motion=d['replay'],status=status)
    for i,job in enumerate(source['jobs']):
        if job['reuse'] is not None:
            need(i not in ledger,'duplicate hold')
            records[i],verified[i] = card.pack(i,p.existing()[job['reuse']])
            ledger[i] = dict(motion=records[i]['motion'],status='prior_hold')
    need(len({v['motion'] for v in ledger.values()})==len(ledger),'receipt reused across decisions')
    omitted = {source['anchors'][j]['receipt'] for j in (42,43)}
    need(omitted.isdisjoint(card.groups()['matched_origin']),'changed balanced subset')
    doc = dict(schema='rua-reoffer-complete-pair-sensitivity-v1',registration=card.PLAN,observer=card.OBSERVER,
               scheduled=96,returns=48,full_score=None,omitted_pair=21,omitted_slots=list(OMIT),quarantine=[84],
               ledger={str(i):r for i,r in ledger.items()},new_physical=len(ledger)-2,prior_holds=2,
               bindings={str(s):sha(encode(rows)) for s,rows in parts.items()},
               pending=sorted(set(range(96))-ledger.keys()),sensitivity=None)
    if doc['pending']:
        return doc,None
    need(len(records)==95 and len(costs)==93,'missing successful audits')
    reg = screened_plan()
    marker,_ = value.register(reg)
    rows = [records[i] for i in range(96) if i not in OMIT]
    out = value.results(reg,marker,rows)
    need(len(rows)==92 and len(out)==46 and all(out[row['parent']][row['side']]==verified[i]
         for i,row in records.items() if i not in OMIT),'disagrees with measured outcomes')
    mapping = {menu:{k:v for k,v in m.items() if k not in omitted} for menu,m in card.choices().items()}
    samples = {}
    for side in value.SIDES:
        cs = [v for i,v in sorted(costs.items()) if i not in OMIT and records[i]['side']==side]
        totals = {k:sum(x[k] for x in cs) for k in ('ticks','complete_calls','sim_s','wall_s','blocked_s')}
        samples[side] = dict(n=len(cs),**totals)
    doc['sensitivity'] = dict(external=marker,requests=len(out)//2,returns=len(out),
        starts=len({m['reset'] for m in source['anchors'] if m['receipt'] in out}),by_return=out,
        new_costs=samples,scores=card.breakdown(out,mapping,filtered=True),
        evidence=value.digest(sorted(rows,key=lambda r:r['key'])),decisions={k:value.digest(m) for k,m in mapping.items()})
    return doc,(reg,rows,mapping)


def check(write=False,export=None):
    doc,data = collect(load())
    f = HERE/'screened.json'
    need(not (HERE/'card.json').exists(),'all-exclusive card not permitted')
    if doc['pending']:
        need(not write and export is None and not f.exists(),'missing trial or stale results')
        return doc
    if write:
        save(f,doc)
    need(encode(read(f))==encode(doc),'audit changed')
    if export is not None:
        reg,rows,mapping = data
        export.mkdir(parents=True)
        save(export/'plan.json',reg)
        save(export/'branches.json',rows)
        for menu,m in mapping.items():
            save(export/(menu+'.json'),m)
    return doc


def display(doc):
    print('197 | no full score | quarantined',doc['quarantine'],'| omitted pair',doc['omitted_pair'],
          '| unaccounted',len(doc['pending']))
    if not doc['pending']:
        s = doc['sensitivity']
        print('Complete-pair sensitivity only:',s['requests'],'pairs,',s['returns'],'returns')
        for name in ('all','positive','negative','matched_origin'):
            g = s['scores'][name]
            x = g['strict']
            print(name,'| n',g['returns'],'| hold / retry',x['always_hold'],x['always_retry'],
                  '| only hold / only retry',x['only_hold'],x['only_retry'],'| oracle',x['oracle'])
        for menu,m in s['scores']['all']['by_menu'].items():
            x = m['strict']
            print('Acceptance rule (not live):',menu,'| retries',x['retries'],'| projected strict',x['successes'])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true')
    ap.add_argument('--export',type=Path)
    result = check(**vars(ap.parse_args()))
    print(sha(encode(result)))
    display(result)
