"""Read-only stage verification after final retirement. Never runs a model, renderer or replay."""
import argparse
from collections import Counter
import gzip
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import sensitivity501 as s
from sensitivity501 import bank, HERE, canonical, digest, fit, need, read, save, sha, task

SUFFIX = '879998c7348370d5e1da0e4c31ea901e82a7a51a9747cbe50a44e2db1d498659'
CUT = '6b5e85452292cadf56c7cd765c6fe7f4b27895300d0fcf78d8cbdde574e81c74'
STATUS = ['verified']*5+['unknown']+['verified']*27+['replay']*3+['unknown']+['unused']*27
NAMES = dict(verified='replayed',unknown='interrupted',replay='unverified_tape',unused='not_issued')


def plans():
    p,data = bank.locked()
    a,b = read(HERE/'interruption.json'),read(HERE/'frontier.json')
    need(digest(p)==s.PLAN and digest(a)==s.FRONTIER and digest(b)==CUT and
         digest(read(HERE/'partial.release.json'))==s.PERMIT and digest(read(HERE/'suffix.release.json'))==SUFFIX and
         not any((HERE/k).exists() for k in ('pilot.seal.json','rest.seal.json','partial.seal.json','attrition.seal.json')),
         'wrong coverage')
    return p,data,a,b


def extract(path):
    import numpy as np
    import quiescent501 as last
    import frontier501 as f
    p,data,a,b = plans()
    roots = f.v.inventory(path)
    last.check_prior(p,roots)
    name = 'suffix-'+SUFFIX
    root = roots[0]/name
    t = last.permit(p,b)
    need(digest(t)==SUFFIX and read(root/'issued.spent')==t and root.resolve(strict=True)==root and
         [r for r in roots if (r/name).exists()]==roots[:1] and {x.name for x in root.iterdir()}==
         {'issued.spent',*[f'job-{i}' for i in range(12)]},'different suffix frontier')
    for i,lane in enumerate(t['schedule'][:12]):
        loc = root/f'job-{i}'
        need(read(loc/'lane.json')==lane and (read(loc/'closed')==digest(lane) if i<11 else
             lane==dict(action='write',positions=[36]) and not (loc/'closed').exists()), 'different stop')
    train = f.live.material(data,roots)
    mat = np.frombuffer(train,np.uint8).reshape(32,-1)
    need([[int((row.astype(np.int64)*x).sum()) for x in mat] for row in mat]==data[1]['gram'],'wrong RGB Gram matrix')
    records = []
    for i,(j,status) in enumerate(zip(p['jobs'],STATUS,strict=True)):
        stamp,u = f.inspect(data,roots,train,j,status)
        if status!='unused':
            raw = (roots[0]/j['key']/'front.bin').read_bytes()
            y = np.frombuffer(raw,np.uint8).astype(np.int64)
            need([int((x*y).sum()) for x in mat]==u['cross'],'wrong held-out cross terms')
        if status=='replay':
            u = {k:u[k] for k in ('answer','screen','packet','cross')}
        records.append(dict(key=j['key'],status=NAMES[status],receipt=stamp,record=u))
    doc = dict(plan=s.PLAN,frontier=CUT,suffix=SUFFIX,positions=records,complete_score=None)
    derive(p,data,a,b,doc)
    buf = (canonical(doc)+'\n').encode('ascii')
    need(not any(z in buf for z in (b'\\',b'@',b'/data/',b'D:/',b'GPU-')),'unexpected private data')
    with (HERE/'observed.json.gz').open('xb') as out:
        out.write(gzip.compress(buf,mtime=0))
    save(HERE/'observed.seal.json',dict(evidence=digest(doc),complete_score=None))


def unissued(j):
    q = task.generate(j['index'],2*j['slot'])[0]
    return dict(index=j['index'],request=j['request'],room=q['room'],arm=j['model'][1],train=j['model'][0],
                target=fit.learner.requested(q['instruction']),selected=None,side=None,margin=None,match=None,
                **dict.fromkeys(s.MISSING))


def derive(p,data,a,b,doc):
    need(set(doc)=={'plan','frontier','suffix','complete_score','positions'} and doc['complete_score'] is None and
         doc['plan']==s.PLAN and doc['frontier']==CUT and doc['suffix']==SUFFIX,'wrong evidence type')
    out,draws = [],{}
    for j,st,z,x1,x2 in zip(p['jobs'],STATUS,doc['positions'],a['slots'],b['slots'],strict=True):
        u = z['record']
        need(set(z)=={'key','status','receipt','record'} and z['status']==NAMES[st] and z['key']==j['key'] and
             bank.keyset(j)==x1['ids']==x2['ids'],'changed position')
        for x in (x1,x2):
            if x['state']!='unused':
                need(x['primary']==z['receipt'],'prefix changed')
        if x2['state'] in ('verified','unknown'):
            need(x2['row']==digest(u),'verified receipt changed')
        if st=='unused':
            need(u is None and z['receipt'] is None,'imputed answer')
            r = unissued(j)
        else:
            need(draws.setdefault(j['index'],u['cross'])==u['cross'],'mismatched paired view')
            if st=='verified':
                need(z['receipt']==digest({k:q for k,q in u.items() if k not in ('replay_ns','replayed')}),
                     'wrong primary commitment')
                r = bank.item(data,j,u)
            else:
                need((st=='unknown' and z['receipt']==digest(u)) or
                     (st=='replay' and bank.v.valid(z['receipt']) and z['receipt']!=digest(u)), 'wrong scope')
                r = s.cut(data,j,u)
        out.append(dict(r,status=z['status']))
    return out


def metrics(rows):
    by_start = {}
    for r in rows:
        by_start.setdefault(r['index'],[]).append(r)
        need(all((r[k] is not None)==(r['status']=='replayed') for k in s.MISSING) and
             (r['match'] is None)==(r['status']=='not_issued'),'imputed stage')
    pairs = list(by_start.values())
    need(len(pairs)==16 and len(rows)==32 and all(len(q)==2 and len({x['target'] for x in q})==2 for q in pairs),
         'incomplete paired roster')
    result = dict(planned=32,starts=16,decisions=sum(r['match'] is not None for r in rows),
                  replayed=sum(r['strict'] is not None for r in rows))
    for k in ('match','strict','tolerant','nominal','other_strict','gripped'):
        bits = [r[k] for r in rows]
        result[k] = dict(observed=bits.count(True),bounds=s.bounds(bits),
                         both_bounds=s.bounds([s.joined(a[k],b[k]) for a,b in pairs]))
    return result


def paired(rows,field):
    arms = [{x['request']:x[field] for x in rows if x['arm']==k} for k in 'BU']
    b,u = arms
    need(b.keys()==u.keys() and len(b)==32,'unmatched conditions')
    complete = [k for k in b if b[k] is not None and u[k] is not None]
    overlap = Counter((b[k],u[k]) for k in complete)
    blo,bhi = s.bounds(list(b.values()))
    ulo,uhi = s.bounds(list(u.values()))
    return dict(n=len(complete),both=overlap[True,True],named_only=overlap[True,False],
                anonymous_only=overlap[False,True],neither=overlap[False,False],net_bounds=[blo-uhi,bhi-ulo])


def descriptive(rows,field):
    ids = sorted({r['index'] for r in rows}-{r['index'] for r in rows if r[field] is None})
    def one(arm):
        pairs = [[r for r in rows if r['index']==i and r['arm']==arm] for i in ids]
        need(all(len(q)==2 for q in pairs),'wrong group')
        return dict(correct=sum(x[field] for pair in pairs for x in pair),both=sum(a[field] and b[field] for a,b in pairs),
                    switched=sum(a['side']!=b['side'] for a,b in pairs))
    return dict(indices=ids,starts=len(ids),requests=2*len(ids),B=one('B'),U=one('U'))


def summary(rows):
    live = [r for r in rows if r['status']=='replayed']
    return dict(complete_score=None,planned=64,status=dict(Counter(r['status'] for r in rows)),
                arms={k:metrics([r for r in rows if r['arm']==k]) for k in 'BU'},
                matched={k:paired(rows,k) for k in ('match','strict')},
                complete_starts_descriptive={k:descriptive(rows,k) for k in ('match','strict')},
                observed_transport=dict(replayed=len(live),ticks=280*len(live),different_tapes=len({r['actions'] for r in live}),
                                        **{k:sum(r[k] for r in live) for k in s.DURATION}))


def example():
    p,data,a,b = plans()
    doc = bank.unpack(HERE/'observed.json.gz')
    need(read(HERE/'observed.seal.json')==dict(evidence=digest(doc),complete_score=None),'changed archive')
    rows = derive(p,data,a,b,doc)
    return dict(panel='role-transfer',evidence=digest(doc),card=summary(rows),rows=rows,
                notice='Incomplete two-fold RGB routing calibration; privileged motor. Not a full model or pretraining OOD score.')


def text_card(report):
    c = report['card']
    lines = [report['notice'],'role | confirmed choices | confirmed strict | strict bounds on 32 planned']
    for label,k in [('named bystander','B'),('anonymous bystander','U')]:
        m = c['arms'][k]
        lo,hi = m['strict']['bounds']
        lines.append(f"{label} | {m['match']['observed']}/{m['decisions']} | {lo}/{m['replayed']} | {lo}..{hi}")
    for k in ('match','strict'):
        t = c['complete_starts_descriptive'][k]
        lines.append(f"Both instructions {k} (complete starts only): B {t['B']['both']}/{t['starts']}, "
                     f"U {t['U']['both']}/{t['starts']}.")
    lines.append('Full score: unavailable. Unknown events are not failures.')
    return '\n'.join(lines)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--extract',type=Path,help='read-only private inventory for first public extraction')
    cli.add_argument('--save',type=Path)
    cli.add_argument('--expect')
    args = cli.parse_args()
    if args.extract:
        extract(args.extract)
    report = example()
    if args.expect:
        need(digest(report)==args.expect,'wrong report')
    if args.save:
        save(args.save,report)
    print(text_card(report),digest(report))
