"""Incomplete physical-clock evidence: never drop or impute a missed confirmation."""
from collections import Counter
import argparse
import gzip
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import break431 as gap
import audit431 as independent
from break431 import p, h, HERE, canonical, digest, read, need, save

PIN = '4ad4232d3be1683ad0fb01d525580dd22efad745d3e7140702881f2190f8d331'
BLOB = HERE/'incomplete.json.gz'
CARD = HERE/'incomplete.card.json'


def bounds(yes):
    need(len(yes)>0 and all(type(v) is bool or v is None for v in yes),'missing denominator or non-boolean score')
    return dict(n=len(yes),unknown=yes.count(None),lower=yes.count(True),upper=len(yes)-yes.count(False))


def unresolved(receipt,key,index):
    if index==5:
        return gap.invalid(receipt,key)
    if index==6:
        reason = 'host missed confirmation 182: 52039000 ns from due'
        need(receipt['key']==key and receipt['state_count']==receipt['signal_count']==182 and
             receipt['type']=='ValueError' and receipt['error']==h.sha(reason.encode()) and
             h.valid(receipt['states']),'wrong second timeout')
        return dict(receipt=receipt,tick=182,from_due_ns=52_039_000,valid=False,score=None,replay=False)
    need(index==7 and receipt is None,'not the unissued cell')
    return dict(receipt=None,key=key,tick=None,from_due_ns=None,valid=None,score=None,replay=False)


def collect(cat,plan,store):
    proof = read(gap.BOUND)
    root = store/('clock-'+gap.PILOT)
    need(digest(proof)==PIN and read(root/'suffix.spent')==proof and
         read(root/'issued.spent')==p.authorize(plan,'pilot') and not any((store/k).exists() for k in proof['held']),
         'unknown release or unexpected new work')
    s, = h.pairs.select(cat,[p.PHASES['pilot']])
    data = []
    for i,spec in enumerate(plan['batches']['pilot']):
        j = spec['job']
        if i==7:
            need(not (store/j['key']).exists() and not (store/j['key']).is_symlink(),'last key is not empty')
            data.append(unresolved(None,j['key'],i))
        elif i in (5,6):
            folder = store/j['key']
            gap.exact(folder,{'issued.spent','input.bddl','invalid.json'})
            need(read(folder/'issued.spent')==j['key'] and h.sha((folder/'input.bddl').read_bytes())==j['bddl'],
                 'bad physical identity')
            data.append(unresolved(read(folder/'invalid.json'),j['key'],i))
        else:
            data.append(gap.verified(store,s,spec))
    return data


def audit(cat,plan,data):
    t = p.authorize(plan,'pilot')
    proof = read(gap.BOUND)
    need(digest(proof)==PIN and digest(t)==gap.PILOT and len(data)==8 and data[5]==proof['ineligible'] and
         gap.partition(plan,data[:5],data[5]['receipt'])==proof,'superseded interruption or dropped cell')
    s, = h.pairs.select(cat,[p.PHASES['pilot']])
    gaps = s['screen']['start']['gaps_um']
    rows,paths,units = [],[],{}
    for i,(spec,u) in enumerate(zip(plan['batches']['pilot'],data,strict=True)):
        arm,j = spec['arm'],spec['job']
        if i>=5:
            need(u==unresolved(u['receipt'],j['key'],i),'wrong missing attempt')
            rows.append(dict(key=j['key'],arm=arm,side=j['side'],pair=j['pair'],strict=None,retry=None,
                             status='unissued' if i==7 else 'host_overrun',host_miss=u['tick'],from_due_ns=u['from_due_ns']))
            continue
        row = p.grade(s,spec,u)
        units[arm,j['side']] = u
        z = u['motion']['signals']
        side = j['side']
        own = independent.grade(z,gaps[side],side)
        need(all(row[k]==v for k,v in own.items()) and
             row['opposite']==independent.grade(z,gaps[1-side],1-side)['strict'],'independent witness mismatch')
        owners,waits,following = independent.recount(u['trace'])
        a = row['clock']
        need(owners==Counter(direct=a['direct'],skill=a['skill'],hold=a['holds']) and
             waits==Counter(a['pending']) and following==Counter(a['next_tick']),'independent clock mismatch')
        rows.append(row)
    for side in (0,1):
        for c in ('clean','stall'):
            x,y = [units.get((a+'_'+c,side)) for a in ('direct','hybrid')]
            match = p.compare(x,y) if x and y else None
            paths.append(dict(side=side,condition=c,matched=match))
    cells = {a:bounds([r['strict'] for r in rows if r['arm']==a]) for a in p.ARMS}
    return dict(scope='incomplete-pilot-only',stage7_score=None,overall_score=None,real_vlm_calls=0,
                break_pin=PIN,evidence=digest(data),registered=8,issued=7,unissued=1,host_overrun=2,replayed=len(units),valid_ticks=len(units)*280,
                strict_bounds=cells,rows=rows,comparisons=paths)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pairs-zip',type=Path)
    parser.add_argument('--publish',type=Path,metavar='PRIVATE')
    args = parser.parse_args()
    with independent.rua.archive402(args.pairs_zip) as path:
        cat = h.catalog(path)
        plan = p.locked(cat)
    if args.publish:
        doc = collect(cat,plan,args.publish.resolve(strict=True))
        report = audit(cat,plan,doc)
        gap.run.put(BLOB,gzip.compress((canonical(doc)+'\n').encode('ascii'),mtime=0))
        save(CARD,report)
    raw = gzip.decompress(BLOB.read_bytes())
    data = json.loads(raw)
    card = audit(cat,plan,data)
    need(raw==(canonical(data)+'\n').encode('ascii') and canonical(card)==canonical(read(CARD)),'bad seal')
    print('Incomplete pilot; no whole-panel score. Strict count bounds:',canonical(card['strict_bounds']))
    print('Technical comparisons:',canonical(card['comparisons']))
    print('SHA-256',digest(card))
