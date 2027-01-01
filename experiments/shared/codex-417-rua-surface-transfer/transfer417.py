"""Known fitting history applies only to the exact frozen 404 Hybrid actor."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/'codex-404-rua-crossed-reference-parity'
sys.path[:0] = [str(OLD),str(HERE.parents[2]/'scripts')]
import read404 as old
import vla_diag_rua_surface as surf
from vla_diag_pair_host import canonical,digest,need,read,save,sha,source
h = surf.h
PILOT = (0,4,24,28,35,43)
PHASES = dict(pilot=PILOT,rest=tuple(i for i in range(48) if i not in PILOT))
SURFACES = ('main','kitchen','living')
REFERENCE = '590ec3116a7e72baa7eb54176d67a9a8aa8c79d726ff6131ecc7253526807f30'


def check_split(train,tests,seen):
    need(len(train)==8 and {s['room'] for s in train}=={'study'} and len(tests)==48 and
         Counter(s['room'] for s in tests)=={k:16 for k in SURFACES},'surface or extent changed')
    for get in (lambda s:[s['id']],lambda s:[s['seed']],lambda s:s['requests'],lambda s:s['bddl'],
                lambda s:[(s['room'],*sorted(s['items']))],lambda s:[s['screen']['start']['reset']],
                lambda s:list(s['screen']['rgb'].values())):
        a,b = ({v for s in items for v in get(s)} for items in (train,tests))
        need(not a.intersection(b),'training leakage')
    need(seen=={tuple(x) for s in train for x in s['meanings']} and len(seen)==4,'unverified meaning roster')
    cells = {}
    for surface in SURFACES:
        cells[surface] = {}
        for label,known in [('seen_pair',True),('new_pair',False)]:
            subset = [s for s in tests if s['room']==surface and (tuple(s['meanings'][0]) in seen)==known]
            pairs = [tuple(x) for s in subset for x in s['meanings']]
            directions = [d<0 for s in subset for d in s['screen']['start']['gaps_um']]
            need(len(subset)==8 and all((p in seen)==known for p in pairs) and
                 sum(s['index'] in PILOT for s in subset)==1 and set(Counter(pairs).values())=={4} and
                 Counter(p[0] for p in pairs)==Counter({k:8 for k,_ in seen}) and
                 Counter(p[1] for p in pairs)==Counter({k:4 for _,k in seen}) and sum(directions)==8,
                 'unbalanced exposure or pilot')
            cells[surface][label] = [s['id'] for s in subset]
    return cells


def design(cat):
    earlier = old.plans(cat)
    ref = old.summarize([old.check(cat,earlier,p) for p in old.PHASES])
    need(digest(ref)==REFERENCE,'different reference')
    training = read(OLD/'training.json')
    dev = training['development']
    train = old.select(cat,[s['index'] for s in dev])
    seen = {tuple(x['meaning']) for s in dev for x in s['examples']}
    cells = check_split(train,old.select(cat,range(48)),seen)
    actor = earlier['pilot']['hybrid']['actor']
    prior = {j['key'] for phase in earlier.values() for arm in phase.values() for j in arm['registration']['jobs']}
    plans,keys = {},set()
    for phase,ids in PHASES.items():
        selected = [s['id'] for s in old.select(cat,ids)]
        plan = plans[phase] = h.freeze(cat,selected,actor['upper'],actor['skill'],old.FIT,20)
        need(plan['actor']==actor,'changed actor')
        keys.update(j['key'] for j in plan['registration']['jobs'])
    need(len(keys)==96 and not keys&prior,'repeated jobs')
    return dict(reader=source(Path(__file__)),card=source(Path(surf.__file__)),old_reader=source(Path(old.__file__)),
                fit=old.FIT,training=digest(training),reference=REFERENCE,cells=cells,
                seen=sorted(map(list,seen)),plans={p:digest(v) for p,v in plans.items()}),plans


def permit(bundle,phase):
    spec,plans = bundle
    return dict(design=digest(spec),phase=phase,pin=digest(plans[phase]),ids=plans[phase]['ids'])


def qualify(cat,bundle,phase,folder,store):
    old.actor_check(folder)
    spec,plans = bundle
    p = plans[phase]
    need(store.resolve(strict=True).is_dir() and not (store/'STOP').exists(),'unavailable store')
    need(not (store/('batch-'+digest(p))).exists() and
         all(not (store/j['key']).exists() for j in p['registration']['jobs']),'already issued')
    for prior in old.PHASES:
        ev = json.loads(gzip.decompress((OLD/(prior+'.json.gz')).read_bytes()))['hybrid']
        for r in ev['ledger']['records']:
            k = r['binding']['key']
            need(read(store/k/'issued.spent')==k and read(store/k/'measured.json')['record']==r,'wrong store')


def issue(cat,bundle,phase,folder,store):
    from vla_diag_pair_runtime import dispatch
    qualify(cat,bundle,phase,folder,store)
    if phase=='rest':
        check(cat,bundle,'pilot')
    need(read(HERE/(phase+'.release.json'))==permit(bundle,phase) and
         not (HERE/(phase+'.seal.json')).exists(),'not authorized')
    p = bundle[1][phase]
    dispatch(cat,p,digest(p),store,folder/'hybrid.py',folder/'direct.py')
    old.actor_check(folder)


def grade(cat,bundle,phase,ev):
    spec,plans = bundle
    plan = plans[phase]
    part = surf.verified(cat,plan,digest(plan),ev,digest(ev))
    heads = read(OLD/'fit.json')['heads']
    lookup = {s['id']:s for s in h.pairs.select(cat,plan['ids'])}
    for r,t in zip(part['rows'],ev['traces'],strict=True):
        need([x['writer'] for x in t['blocks']]==['skill']*10+['direct']*4,'unexpected ownership')
        group = lookup[r['pair']]
        expected = int(group['screen']['start']['gaps_um'][r['side']]<0)
        chosen = heads[['butter','chocolate_pudding'].index(r['mover'])].index(t['commands'])
        label = 'seen_pair' if [r['mover'],r['reference']] in spec['seen'] else 'new_pair'
        need(r['pair'] in spec['cells'][r['surface']][label],'training label changed')
        r.update(right_head=expected==chosen,exposure=label,chosen=('near','far')[chosen],
                 wanted=('near','far')[expected])
    return part


def check(cat,bundle,phase):
    need(read(HERE/(phase+'.release.json'))==permit(bundle,phase),'unmatched release')
    raw = gzip.decompress((HERE/(phase+'.json.gz')).read_bytes())
    ev = json.loads(raw)
    need(raw==(canonical(ev)+'\n').encode('ascii'),'altered evidence encoding')
    part = grade(cat,bundle,phase,ev)
    need(read(HERE/(phase+'.seal.json'))==dict(evidence=digest(ev),report=digest(part)),'wrong closure')
    return part


def publish(cat,bundle,phase,store):
    need(read(HERE/(phase+'.release.json'))==permit(bundle,phase),'unmatched release')
    plan = bundle[1][phase]
    batch = store/('batch-'+digest(plan))
    ev = read(batch/'evidence.json')
    part = grade(cat,bundle,phase,ev)
    need(read(batch/'plan.json')==plan and digest(read(batch/'result.json'))==part['native'] and
         read(batch/'receipts.json')==ev['ledger'],'changed local artifacts')
    for j,r,t in zip(plan['registration']['jobs'],ev['ledger']['records'],ev['traces'],strict=True):
        folder = store/j['key']
        tape = (folder/'applied.bin').read_bytes()
        tr = {k:v for k,v in t.items() if k not in ('replayed','replay_ns')}
        need(read(folder/'issued.spent')==j['key'] and read(folder/'measured.json')==dict(record=r,trace=tr) and
             read(folder/'trace.json')==t and read(folder/'replay.spent')==dict(commands=t['commands'],motion=t['replayed']) and
             sha((folder/'input.bddl').read_bytes())==j['bddl'] and sha(tape)==t['commands'] and
             [sha(tape[i:i+560]) for i in range(0,len(tape),560)]==[b['applied'] for b in t['blocks']],
             'wrong issued identity, actions, or replay')
    raw = (canonical(ev)+'\n').encode('ascii')
    need(not any(v in raw for v in (b'@',b'D:/',b'/data/',b'GPU-',b'.bin')), 'private data in projection')
    with (HERE/(phase+'.json.gz')).open('xb') as f:
        f.write(gzip.compress(raw,mtime=0))
    save(HERE/(phase+'.seal.json'),dict(evidence=digest(ev),report=digest(part)))
    return check(cat,bundle,phase)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument('--freeze',action='store_true')
    for op in ('preflight','release','issue','publish'):
        group.add_argument('--'+op,choices=PHASES)
    group.add_argument('--verify',choices=(*PHASES,'both'))
    cli.add_argument('--actor',type=Path)
    cli.add_argument('--store',type=Path)
    args = cli.parse_args()
    book = h.catalog(args.archive)
    bundle = design(book)
    if args.freeze:
        for phase in PHASES:
            qualify(book,bundle,phase,args.actor,args.store)
        save(HERE/'design.json',bundle[0])
        print(digest(bundle[0]),canonical(bundle[0]))
    else:
        need(canonical(read(HERE/'design.json'))==canonical(bundle[0]),'design drift')
        if args.preflight or args.release:
            phase = args.preflight or args.release
            qualify(book,bundle,phase,args.actor,args.store)
            spec = permit(bundle,phase)
            if args.release:
                if phase=='rest':
                    check(book,bundle,'pilot')
                save(HERE/(phase+'.release.json'),spec)
            print(digest(bundle[0]),canonical(spec))
        elif args.issue:
            issue(book,bundle,args.issue,args.actor,args.store)
        else:
            if args.publish:
                parts = [publish(book,bundle,args.publish,args.store)]
            else:
                parts = [check(book,bundle,p) for p in (PHASES if args.verify=='both' else [args.verify])]
            result = surf.combine(parts)
            print(digest(result),canonical(result['card']))
