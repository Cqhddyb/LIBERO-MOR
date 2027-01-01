"""No simulator required to compile the locked panel or verify a sealed physical batch."""
import argparse
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE),str(ROOT/'scripts')]
import vla_diag_atlas_drawer_aperture as task
from vla_diag_pair_host import canonical, digest, need, save, read, valid, source, host_pin

PHASES = {'pilot':[0,1], 'rest':[2,3,4,5,6,7]}
ARMS = ['five','ten','idle']
RULE = 'inward-pad-target-aperture-v1'


def design():
    env = ROOT/'libero/libero/envs'
    files = [Path(__file__), HERE/'control434.py', Path(task.__file__),env/'objects/articulated_objects.py',
             env/'object_states/base_object_states.py',env/'regions/object_property_sampler.py']
    files.extend(env.parent/'assets/articulated_objects'/(c+'.xml') for c in ('wooden_cabinet','white_cabinet'))
    sources = {f.relative_to(ROOT).as_posix():source(f) for f in files}
    groups = []
    for i in range(len(task.STARTS)):
        (a,x),(b,y) = [task.generate(i,j) for j in (0,1)]
        need(x.replace(a['instruction'],'')==y.replace(b['instruction'],'') and a['instruction']!=b['instruction'] and
             a['seed']==b['seed'] and a['reset']==b['reset'], 'not language only')
        req = [a['request'],b['request']]
        groups.append(dict(index=i,seed=a['seed'],surface=a['surface'],cabinet=a['cabinet'],reset=a['reset'],
                           requests=req,bddl=[a['bddl'],b['bddl']],keys=[digest([RULE,req,k]) for k in ARMS]))
    need(len({r['seed'] for r in groups})==len({r['reset'] for r in groups})==len(groups)==8 and
         len({k for r in groups for k in r['requests']})==16 and len({k for r in groups for k in r['keys']})==24,
         'duplicate request, reset or key')
    return dict(version=task.VERSION,host=host_pin(),rule=RULE,phases=PHASES,arms=ARMS,groups=groups,sources=sources)


def inspect(job,spec):
    stem,table,kind,_ = task.ARENAS[job['surface']]
    cab = job['cabinet']
    name = cab+'_1'
    init = [['on',name,table+'_cab_slot'],['on','butter_1',table+'_butter_slot'],
            ['open',name+'_top_region'],*job['guards']]
    need(spec['problem_name']=='libero_'+stem+'_manipulation' and spec['fixtures']=={kind:[table],cab:[name]} and
         spec['objects']=={'butter':['butter_1']} and spec['obj_of_interest']==[name] and
         spec['initial_state']==init and spec['goal_state']==job['guards'] and len(spec['regions'])==5 and
         ' '.join(spec['language_instruction'])==job['instruction'],'native parse mismatch')
    rotation = 0. if job['side']==1 else 3.141592653590
    need(spec['regions'][table+'_cab_slot']['yaw_rotation']==[rotation,rotation],'yaw mismatch')


def syntax():
    import runpy
    from tempfile import TemporaryDirectory
    parse = runpy.run_path(str(ROOT/'libero/libero/envs/bddl_utils.py'))['robosuite_parse_problem']
    with TemporaryDirectory() as tmp:
        for i in range(len(task.STARTS)):
            for j in (0,1):
                job,text = task.generate(i,j)
                path = Path(tmp)/(job['request']+'.bddl')
                path.write_bytes(text.encode())
                inspect(job,parse(str(path)))
    need(not {'libero','mujoco','robosuite','torch'} & set(sys.modules),'unexpected import')
    print('native syntax: 16 unique generated requests')


def locked():
    p = design()
    need(canonical(p)==canonical(read(HERE/'plan.json')),'source, stack or schedule mismatch')
    return p


def release(p,phase):
    previous = None
    if phase=='rest':
        prior = check(p,'pilot')
        need(prior['eligible']==2,'pilot did not pass both pairs')
        previous = digest(prior)
    return dict(plan=digest(p),phase=phase,previous=previous,groups=PHASES[phase])


def assess(p,phase,doc):
    permit = release(p,phase)
    need(permit==read(HERE/(phase+'.release.json')) and doc['release']==digest(permit),'unissued batch')
    groups = []
    for i,units in zip(PHASES[phase],doc['groups'],strict=True):
        spec = p['groups'][i]
        motions,rows,frames = set(),[],set()
        for j,(u,key) in enumerate(zip(units,spec['keys'],strict=True)):
            t,screen = u['motion'],u['screen']
            initial = screen['start']
            frames.add(digest(screen))
            need(t['key']==key and t['start']==digest(initial) and t['sim_us']==14000000 and type(t['sim_us']) is int and
                 0<=initial['drawer_drift_um']<=1000 and 0<=initial['butter_drift_um']<=2000 and
                 all(valid(v) for v in (t['commands'],t['states'],t['raw'],initial['end'],initial['reset'],
                     initial['fixture'],screen['mask'],*screen['rgb'].values())) and
                 set(screen['rgb'])=={'agentview','robot0_eye_in_hand'} and len(screen['pixels'])==3 and
                 u['replayed']==digest(t) and all(type(u[k]) is int and 0<u[k]<task.WALL for k in ('wall_ns','replay_ns')),
                 'missing clock, input or physical replay')
            motions.add(t['commands'])
            grades = [task.score(initial['q_um'],choice,t['signals']) for choice in (0,1)]
            need(not all(g['strict'] for g in grades),'both apertures passed')
            rows.append(dict(arm=ARMS[j],grades=grades))
        need(len(motions)==3,'identical control paths')
        reasons = []
        if len(frames)!=1:
            reasons.append('screen')
        if not all(u['screen']['pixels'][0]>=64 and u['screen']['pixels'][1]>=32 for u in units):
            reasons.append('visibility')
        for j in (0,1):
            if not rows[j]['grades'][j]['strict'] or rows[j]['grades'][1-j]['strict']:
                reasons.append(ARMS[j])
        if any(g['strict'] for g in rows[2]['grades']):
            reasons.append('idle')
        groups.append(dict(index=i,eligible=not reasons,excluded=reasons,screen=screen,rows=rows))
    return dict(candidate_groups=len(groups),eligible=sum(g['eligible'] for g in groups),groups=groups,
                attempts=3*len(groups),replays=3*len(groups),ticks=840*len(groups),policy_score=None)


def check(p,phase):
    raw = gzip.decompress((HERE/(phase+'.json.gz')).read_bytes())
    doc = json.loads(raw)
    need(raw==(canonical(doc)+'\n').encode('ascii'),'bad canonical encoding')
    report = assess(p,phase,doc)
    need(read(HERE/(phase+'.seal.json'))==dict(evidence=digest(doc),report=digest(report)), 'bad seal')
    return report


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    how = cli.add_mutually_exclusive_group(required=True)
    how.add_argument('--syntax',action='store_true')
    how.add_argument('--freeze',action='store_true')
    how.add_argument('--release',choices=PHASES)
    how.add_argument('--verify',choices=PHASES)
    args = cli.parse_args()
    if args.syntax:
        syntax()
    else:
        if args.freeze:
            save(HERE/'plan.json',design())
        plan = locked()
        print('plan',digest(plan))
        if args.release:
            token = release(plan,args.release)
            save(HERE/(args.release+'.release.json'),token)
            print('proposed release',digest(token))
        if args.verify:
            r = check(plan,args.verify)
            print('eligible',r['eligible'],'of',r['candidate_groups'],'no policy score',digest(r))
