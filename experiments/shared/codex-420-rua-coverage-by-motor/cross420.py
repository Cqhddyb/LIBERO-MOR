"""Paired 2x2 comparisons. Read-only except for explicit, separately issued phases."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import fit420 as f
from fit420 import HERE, MODES, ROOMS, canonical, digest, h, need, read, save, sha, source
import vla_diag_rua_surface as surf

DESIGN = '2edd103558ab83296230a6b8e366deb64bb37f753c65d80086f17481c9683ca1'
FIT = '1b28ba832eb61aa1bfc9e13b483a891e2cf334c69e0dacbeb4535d42da7b7f3a'
PRIOR = 'b3dcb85dbb701aefc368ebf1747ada2a0826bb14f853c948eb65ebc3044c69d2'
PHASES = ('pilot','rest')
ARMS = tuple(room+'-'+m for room in ROOMS[:3] for m in MODES)
CELLS = tuple(c+'_'+m for c in ('substitute','covered') for m in MODES)


def expected_size(plans,p):
    counts = Counter(j['pair'] for arm in plans[p].values() for j in arm['registration']['jobs'])
    need(len(counts)==(3 if p=='pilot' else 21) and set(counts.values())=={8},'phase must cover four arms and both instructions')
    return sum(counts.values())


def prepare(cat):
    design,fit = f.locked(cat),read(HERE/'fit.json')
    need(digest(design)==DESIGN and digest(fit)==FIT and set(fit)==set(ARMS) and
         f.permission(design)==read(HERE/'images.release.json'),'different training history')
    plans = {p:{} for p in PHASES}
    pins = design['sources']
    jobs = set()
    for name in ARMS:
        pool,mode = name.split('-')
        a = fit[name]
        need(a['rooms']==['study',pool] and a['mode']==mode and a['plan']==DESIGN,'changed variant')
        for k in ('centers.bin','visual.bin'):
            need(a['files'][k]==fit[pool+'-pooled']['files'][k],'vision changed within training pair')
        for p in PHASES:
            plan = h.freeze(cat,design['tests'][pool][p],pins['upper420.py'],pins['motor420.py'],digest(a),20)
            plans[p][name] = plan
            for job in plan['registration']['jobs']:
                need(job['key'] not in jobs,'repeated job')
                jobs.add(job['key'])
    need(sum(expected_size(plans,p) for p in PHASES)==len(jobs)==192,'incomplete jobs')
    return fit,plans


def permit(plans,p):
    return dict(fit=FIT,phase=p,reader=source(Path(__file__)),surface=source(Path(surf.__file__)),
                prior=digest(read(HERE/'pilot.seal.json')) if p=='rest' else None,
                plans={a:digest(plans[p][a]) for a in ARMS})


def validate_actor(root,fit,name):
    folder = root/name
    files = fit[name]['files']
    need(set(p.name for p in folder.iterdir())==set(files).union(p.name for p in f.FILES),'wrong actor folder')
    for p in f.FILES:
        need(source(folder/p.name)==source(p),'policy changed')
    for k,v in files.items():
        need(sha((folder/k).read_bytes())==v,'weights changed')
    return folder


def fresh(plan,store):
    need(not (store/('batch-'+digest(plan))).exists() and
         not any((store/j['key']).exists() for j in plan['registration']['jobs']),'launch refused: spent request')


def qualify(root,store,fit,plans,p):
    need(root.resolve(strict=True).parent==store.resolve(strict=True).parent and not store.resolve().is_relative_to(h.ROOT)
         and digest(read(root/'fit.json'))==FIT and digest(read(root/'design.json'))==DESIGN,'wrong stores')
    prior = read(store/('batch-'+PRIOR)/'plan.json')
    need(digest(prior)==PRIOR and all(read(store/j['key']/'issued.spent')==j['key']
         for j in prior['registration']['jobs']),'not the original permanent ledger')
    need(not (HERE/(p+'.seal.json')).exists() and not (root/(p+'.spent')).exists() and
         not (store/'STOP').exists() and not (root/'STOP').exists(),'spent or stopped')
    for name in ARMS:
        validate_actor(root,fit,name)
        fresh(plans[p][name],store)


def resources(root,store):
    import ctypes
    import shutil
    status = (ctypes.c_uint64*8)()
    status[0] = ctypes.sizeof(status)
    need(sys.platform=='win32' and ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
         and status[2]>8*2**30 and shutil.disk_usage(store).free>20*2**30 and
         not (store/'STOP').exists() and not (root/'STOP').exists(),'stopped or insufficient resources')


def issue(cat,fit,plans,p,root,store):
    from concurrent.futures import ThreadPoolExecutor
    from vla_diag_pair_runtime import dispatch
    qualify(root,store,fit,plans,p)
    resources(root,store)
    ticket = permit(plans,p)
    need(read(HERE/(p+'.release.json'))==ticket,'unsigned phase')
    save(root/(p+'.spent'),ticket)
    def run(name):
        folder = validate_actor(root,fit,name)
        plan = plans[p][name]
        pin = ticket['plans'][name]
        h.check_plan(cat,plan,pin)
        dispatch(cat,plan,pin,store,folder/'upper420.py',folder/'motor420.py')
        validate_actor(root,fit,name)
        print('closed',name,p,flush=True)
    # Only the two actors for one training pool can be in flight. No retries.
    with ThreadPoolExecutor(max_workers=2) as executor:
        for pool in ROOMS[:3]:
            resources(root,store)
            batch = [executor.submit(run,pool+'-'+mode) for mode in MODES]
            for future in batch:
                future.result()


def annotate(s,r,t,fit):
    need([b['writer'] for b in t['blocks']]==['skill']*10+['direct']*4,'unexpected authority')
    mover = ('butter','chocolate_pudding').index(r['mover'])
    found = [(k,j) for k,bank in enumerate(fit['heads']) for j,v in enumerate(bank[mover]) if v==t['commands']]
    need(len(found)==1,'unidentifiable motion')
    k,j = found[0]
    pool = fit['rooms'][1]
    target = r['surface']
    need(target in ROOMS[:3] and pool in (target,ROOMS[(ROOMS.index(target)+1)%3]),'incorrect substitution')
    r.update(exposure='covered' if target==pool else 'substitute',mode=fit['mode'],pool=pool,
             group=fit['rooms'][k] if fit['mode']=='routed' else None,packet=t['blocks'][0]['packet'],
             right_head=j==int(s['screen']['start']['gaps_um'][r['side']]<0))


def measure(cat,fit,plans,p,ev):
    need(set(ev)==set(ARMS),'missing actor')
    rows,bindings,transport = [],{},Counter()
    for name in ARMS:
        plan = plans[p][name]
        starts = {s['id']:s for s in h.pairs.select(cat,plan['ids'])}
        part = surf.verified(cat,plan,digest(plan),ev[name],digest(ev[name]))
        for r,t in zip(part['rows'],ev[name]['traces'],strict=True):
            annotate(starts[r['pair']],r,t,fit[name])
            rows.append(r)
        bindings[name] = {k:part[k] for k in ('actor','pin','seal','native','transport')}
        transport.update(part['transport'])
    need(len(rows)==transport['episodes']==transport['replays']==expected_size(plans,p),'wrong phase size')
    return dict(phase=p,rows=rows,bindings=bindings,transport=dict(transport))


def contrast(before,after):
    need(before.keys()==after.keys() and before and all(type(v) is bool for side in (before,after) for v in side.values()),
         'unpaired or invalid outcomes')
    q = Counter((before[k],after[k]) for k in before)
    return dict(n=len(before),gain=q[False,True],loss=q[True,False],both=q[True,True],neither=q[False,False],
                net=q[False,True]-q[True,False])


def effects(cells,metric):
    a,b,c,d = [{k:r[metric] for k,r in cells[name].items()} for name in CELLS]
    comparisons = dict(coverage_pooled=contrast(a,c),coverage_routed=contrast(b,d),
                       routing_substitute=contrast(a,b),routing_covered=contrast(c,d))
    delta = Counter(d[k]-c[k]-b[k]+a[k] for k in a)
    return dict(comparisons,interaction_net=sum(v*n for v,n in delta.items()),
                interaction_n=len(a),interaction_hist={str(v):delta[v] for v in range(-2,3)})


def summarize(rows):
    cells = {name:{} for name in CELLS}
    for row in rows:
        key = (row['pair'],row['side'])
        name = row['exposure']+'_'+row['mode']
        need(name in cells and key not in cells[name],'duplicate or unplanned cell')
        cells[name][key] = row
    a,b,c,d = cells.values()
    need(a and a.keys()==b.keys()==c.keys()==d.keys(),'missing matched results')
    for key in a:
        q = [side[key] for side in cells.values()]
        need(all(len({r[k] for r in q})==1 for k in ('surface','mover','reference','packet')),'different first packet')
        need(a[key]['pool']==b[key]['pool']!=c[key]['pool']==d[key]['pool'] and
             a[key]['right_head']==b[key]['right_head'] and c[key]['right_head']==d[key]['right_head'],
             'different training or visual decisions within a motor contrast')
        for side in (b,d):
            need(side[key]['group']==side[(key[0],1-key[1])]['group'],'group changed with reference')
    sums = {}
    for k,v in cells.items():
        part = surf.counts(list(v.values()))
        part['selected'] = dict(Counter(r['group'] for r in v.values() if r['group'] is not None))
        sums[k] = part
    return dict(cells=sums,effects={k:effects(cells,k) for k in ('strict','right_head','touched','low_impact')})


def combine(parts):
    totals = Counter()
    for part in parts:
        totals.update(part['transport'])
    rows = [r for part in parts for r in part['rows']]
    return dict(fit=FIT,parts=[digest(p) for p in parts],transport=dict(totals),overall=summarize(rows),
                surfaces={k:summarize([r for r in rows if r['surface']==k]) for k in ROOMS[:3]})


def check(cat,fit,plans,p):
    need(read(HERE/(p+'.release.json'))==permit(plans,p),'changed permit')
    raw = gzip.decompress((HERE/(p+'.json.gz')).read_bytes())
    ev = json.loads(raw)
    need(raw==(canonical(ev)+'\n').encode('ascii'),'noncanonical archive')
    part = measure(cat,fit,plans,p,ev)
    need(read(HERE/(p+'.seal.json'))==dict(evidence=digest(ev),report=digest(combine([part]))),'wrong seal')
    return part


def confirm(store,plan,ev,native):
    folder = store/('batch-'+digest(plan))
    need(read(folder/'receipts.json')==ev['ledger'] and read(folder/'plan.json')==plan and
         digest(read(folder/'result.json'))==native,'wrong batch or native report')
    for j,r,t in zip(plan['registration']['jobs'],ev['ledger']['records'],ev['traces'],strict=True):
        src = store/j['key']
        tr = {k:v for k,v in t.items() if k not in ('replayed','replay_ns')}
        data = (src/'applied.bin').read_bytes()
        need(read(src/'issued.spent')==j['key'] and read(src/'measured.json')==dict(record=r,trace=tr) and
             read(src/'trace.json')==t and read(src/'replay.spent')==dict(commands=t['commands'],motion=t['replayed'])
             and sha((src/'input.bddl').read_bytes())==j['bddl'] and sha(data)==t['commands'] and
             [sha(data[i:i+560]) for i in range(0,len(data),560)]==[b['applied'] for b in t['blocks']],
             'unverified local issue, replay or applied block')


def publish(cat,fit,plans,p,root,store):
    need(read(root/(p+'.spent'))==read(HERE/(p+'.release.json'))==permit(plans,p),'wrong release')
    ev = {name:read(store/('batch-'+digest(plan))/'evidence.json') for name,plan in plans[p].items()}
    part = measure(cat,fit,plans,p,ev)
    for name in ARMS:
        validate_actor(root,fit,name)
        confirm(store,plans[p][name],ev[name],part['bindings'][name]['native'])
    seal = dict(evidence=digest(ev),report=digest(combine([part])))
    raw = (canonical(ev)+'\n').encode('ascii')
    need(not any(v in raw for v in (b'@',b'D:/',b'/data/',b'GPU-',b'.bin')), 'private data')
    with (HERE/(p+'.json.gz')).open('xb') as out:
        out.write(gzip.compress(raw,mtime=0))
    save(HERE/(p+'.seal.json'),seal)
    return check(cat,fit,plans,p)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    op = cli.add_mutually_exclusive_group(required=True)
    for action in ('release','issue','publish'):
        op.add_argument('--'+action,choices=PHASES)
    op.add_argument('--verify',choices=(*PHASES,'both'))
    cli.add_argument('--private',type=Path)
    cli.add_argument('--store',type=Path)
    args = cli.parse_args()
    catalog = h.catalog(args.archive)
    fitted,book = prepare(catalog)
    phase = args.release or args.issue or args.publish or args.verify
    first = [check(catalog,fitted,book,'pilot')] if phase in ('rest','both') else []
    if args.release or args.issue:
        if args.release:
            for stage in (PHASES if phase=='pilot' else ['rest']):
                qualify(args.private,args.store,fitted,book,stage)
            resources(args.private,args.store)
            spec = permit(book,phase)
            save(HERE/(phase+'.release.json'),spec)
            print(digest(spec),canonical(spec))
        else:
            issue(catalog,fitted,book,phase,args.private,args.store)
    else:
        if args.publish:
            part = publish(catalog,fitted,book,phase,args.private,args.store)
        else:
            part = check(catalog,fitted,book,'rest' if phase=='both' else phase)
        report = combine(first+[part] if phase=='both' else [part])
        print(digest(report),canonical(report))
