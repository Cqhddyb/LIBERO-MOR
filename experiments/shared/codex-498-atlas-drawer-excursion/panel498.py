"""Pin fresh starts and one-shot movement controls; read matched return evidence without a simulator."""
import argparse
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OLD = HERE.parent/'codex-434-atlas-drawer-aperture'
sys.path[:0] = [str(HERE),str(ROOT/'scripts'),str(OLD)]
import vla_diag_atlas_drawer_excursion as task
from vla_diag_pair_host import canonical, digest, host_pin, read, save, need, valid, source
import aperture434 as legacy

PHASES = {'dev':[0,1],'transfer':list(range(2,8))}
ARMS = ('four','eight','idle')


def design():
    past = read(OLD/'plan.json')
    need(digest(past)=='30adbab7324fbee493992232d88e71dd2de9cf1ad8dcc2a7ce81b60f8ab6524d', '434 drift')
    paths = [Path(__file__),HERE/'robot498.py',Path(task.__file__),OLD/'plan.json',
             ROOT/'libero/libero/envs/bddl_utils.py',HERE.parent/'codex-155-atlas-fixture-commissioning/motion155.py']
    refs = {k:source(ROOT/k) for k in past['sources']}
    need(refs==past['sources'],'unexpected change to assets or monitor')
    refs.update({k.relative_to(ROOT).as_posix():source(k) for k in paths})
    groups = []
    for i in range(8):
        (a,x),(b,y) = [task.generate(i,j) for j in range(2)]
        need(a['reset']==b['reset'] and x.replace('four centimeters','eight centimeters')==y and
             a['instruction']!=b['instruction'] and a['seed']==b['seed'],'not a language-only pair')
        start = digest([a['seed'],a['reset']])
        keys = [digest([start,'stroke-return',n]) for n in (*task.DEPTHS,0)]
        groups.append(dict(index=i,seed=a['seed'],surface=a['surface'],cabinet=a['cabinet'],reset=a['reset'],
                           start=start,requests=[a['request'],b['request']],bddl=[a['bddl'],b['bddl']],keys=keys))
    for field,count in [('reset',8),('seed',8),('bddl',16),('requests',16),('keys',24)]:
        def items(rows):
            return {k for g in rows for k in (g[field] if isinstance(g[field],list) else [g[field]])}
        new = items(groups)
        need(len(new)==count and new.isdisjoint(items(past['groups'])),'duplicate or old identity')
    return dict(version=task.VERSION,arms=list(ARMS),phases=PHASES,groups=groups,host=host_pin(),sources=refs)


def syntax():
    import runpy
    from tempfile import TemporaryDirectory
    parse = runpy.run_path(str(ROOT/'libero/libero/envs/bddl_utils.py'))['robosuite_parse_problem']
    with TemporaryDirectory() as tmp:
        for i in range(8):
            for j in range(2):
                job,text = task.generate(i,j)
                file = Path(tmp)/(job['request']+'.bddl')
                file.write_bytes(text.encode())
                legacy.inspect(job,parse(str(file)))
    need(not {'libero','mujoco','robosuite','torch'} & set(sys.modules),'unexpected imports')
    print('parsed all 16 generated requests')


def locked():
    p = design()
    need(canonical(p)==canonical(read(HERE/'plan.json')),'changed plan')
    return p


def permit(p,phase):
    prior = None
    if phase=='transfer':
        first = check(p,'dev')
        need(first['eligible']==2,'both development groups must pass')
        prior = digest(first)
    return dict(plan=digest(p),phase=phase,groups=PHASES[phase],previous=prior)


def assess(p,phase,doc):
    release = permit(p,phase)
    need(doc['release']==digest(release) and release==read(HERE/(phase+'.release.json')),'wrong release')
    result = []
    for i,units in zip(release['groups'],doc['groups'],strict=True):
        g = p['groups'][i]
        rows = []
        screens,commands = set(),set()
        for j,(key,u) in enumerate(zip(g['keys'],units,strict=True)):
            m,f = u['motion'],u['screen']
            s = f['start']
            need(m['key']==key and m['start']==digest(s) and m['sim_us']==14_000_000 and
                 type(m['sim_us']) is int and m['bddl']==g['bddl'][int(j==1)] and
                 all(type(u[k]) is int and 0<u[k]<task.WALL for k in ('wall_ns','replay_ns')) and
                 u['replayed']==digest(m) and 0<=s['drawer_drift_um']<=1000 and 0<=s['butter_drift_um']<=2000 and
                 set(f['rgb'])=={'agentview','robot0_eye_in_hand'} and len(f['pixels'])==3 and
                 all(type(x) is int and 0<=x<=65536 for x in f['pixels']) and
                 all(valid(x) for x in (f['mask'],*f['rgb'].values(),s['reset'],s['end'],s['fixture'],
                     s['proprio'],m['commands'],m['states'],m['raw'])), 'unverified motion or screen')
            screens.add(digest(f))
            commands.add(m['commands'])
            grades = [task.score(s['q_um'],target,m['signals']) for target in range(2)]
            need(sum(x['low_impact'] for x in grades)<=1,'ambiguous stroke')
            rows.append(dict(arm=ARMS[j],grades=grades))
        need(len(screens)==1 and len(commands)==3,'unmatched start or repeated commands')
        reasons = []
        if f['pixels'][0]<64 or f['pixels'][1]<32:
            reasons.append('visibility')
        for j,r in enumerate(rows):
            if [x['strict'] for x in r['grades']] != [j==0,j==1] or (j==2 and any(x['low_impact'] for x in r['grades'])):
                reasons.append(r['arm'])
        result.append(dict(index=i,screen=f,rows=rows,eligible=not reasons,excluded=reasons))
    return dict(phase=phase,groups=result,eligible=sum(g['eligible'] for g in result),attempts=3*len(result),
                replays=3*len(result),ticks=840*len(result),policy_score=None)


def check(p,phase):
    buf = gzip.decompress((HERE/(phase+'.json.gz')).read_bytes())
    doc = json.loads(buf)
    need(buf==(canonical(doc)+'\n').encode('ascii'),'bad encoding')
    report = assess(p,phase,doc)
    need(read(HERE/(phase+'.seal.json'))==dict(evidence=digest(doc),report=digest(report)),'wrong evidence')
    return report


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--freeze',action='store_true')
    mode.add_argument('--syntax',action='store_true')
    mode.add_argument('--release',choices=PHASES)
    mode.add_argument('--verify',choices=PHASES)
    args = cli.parse_args()
    if args.syntax:
        syntax()
    else:
        if args.freeze:
            save(HERE/'plan.json',design())
        p = locked()
        print('plan',digest(p))
        if args.release:
            ticket = permit(p,args.release)
            save(HERE/(args.release+'.release.json'),ticket)
            print('release',digest(ticket))
        if args.verify:
            r = check(p,args.verify)
            print('eligible',r['eligible'],'of',len(r['groups']),'report',digest(r))
