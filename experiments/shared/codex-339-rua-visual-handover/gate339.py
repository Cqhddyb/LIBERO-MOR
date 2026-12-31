"""Training-side qualification of two fitted motion banks with frozen visual routing.

Use --verify on public receipts. Acquisition is one-shot, not a test command.
No evaluation-side requests can be issued by this entry point.
"""
import argparse
from contextlib import contextmanager
from functools import lru_cache
import gzip
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import motor339 as motor
from motor339 import HERE, live, q, atlas, reset, pin, read, save, require, encode, digest
from train339 import ROOT, DATA, paths, vision, oc, valid
from read339 import diagnose, old, load

PLAN = '422099e182672185c39cc7cd986bf2f7b4f1bf27d0f0c92b9ec1745e4065bbdd'
FIT = '2a951f0b866690418261f0e8b3dfac5311046674c5d2ad939b80b62d3e53b712'
SCHEMA = 'visual-motor-in-domain-gate-v1'
ORDER = ('140p','140r','240p','240r')


@lru_cache(maxsize=1)
def banks():
    require(encode(motor.design())==encode(read(HERE/'motor-plan.json')) and pin(motor.design())==PLAN,
            'changed motor roster')
    fit = read(HERE/'motor-fit.json')
    require(motor.check_fit(fit)['fits']==FIT, 'changed playback identity')
    return fit['banks']


def restore(who, source):
    models, records = motor.parameters(who,[source])
    require(encode(records)==encode(banks()[who]), 'different fit')
    return models


def registration(label, who, index):
    job = motor.design()['requests'][label]
    scene = atlas.SCENES[job['scene']]
    text = scene.detail(job['goal'])['instruction']
    require(pin(text)==job['instruction'], 'wrong wording')
    identity = [motor.SCHEMA, motor.ORIGINAL, banks()[who], motor.design()['words']]
    return oc.plan(index,pin([motor.SCHEMA,job['request'],job['state']]),text,
                   pin([identity,'first-front',q.FIT]),pin([identity,'no-image-routing']))


def tickets():
    jobs = []
    for idx,label in enumerate(ORDER):
        task = motor.design()['requests'][label]
        require(task['gate'] is True and task['layout']==0 and task['target']==label[0], 'not a training case')
        reg = registration(label,label[0],idx)
        jobs.append(dict(id=label,bank=label[0],arm='direct',registration=reg,key=oc.trial_key(reg,'direct')))
    require(len({j['key'] for j in jobs})==4, 'repeated key')
    return jobs


def contract():
    return dict(schema=SCHEMA,plan=PLAN,fit=FIT,jobs=tickets(),code=digest(Path(__file__)))


def first_grasp(contact, target):
    require(target in contact and all(type(row) is str and len(row)==280 and set(row)<=set('04567')
            for row in contact.values()), 'malformed finger trace')
    for end in range(3,281):
        names = sorted(k for k,v in contact.items() if v[end-3:end]=='777')
        if names:
            return dict(tick=end, bodies=names, correct=names==[target])
    return dict(tick=None,bodies=[],correct=False)


def passed(score):
    return score['first_grasp']['correct'] is True and all(score[k] is True for k in ('strict','tolerant','supported'))


def check_motion(job, row, initial, distances, task):
    """Recount continuous commands, first stable grasp and placement from the private host receipt."""
    require(set(row)=={'id','start','wire','camera_ns','choice','online','replay','dy','events'} and
            row['id']==job['id'] and row['start']==pin(initial), 'mismatched case')
    wire, online = row['wire'],row['online']
    stats = oc.audit_arm(job['registration'],wire)
    calls = wire['rows']
    require(wire['arm']==job['arm'] and wire['key']==job['key'] and calls[0]['packet']==initial['packet'],
            'wrong first packet or permission')
    ns = row['camera_ns']
    require(type(ns) is list and len(ns)==28 and all(type(n) is int and 0<n<=c['ns']['packet']
            for n,c in zip(ns,calls,strict=True)), 'invalid camera cost')
    states, phys = online['state_trace'],online['physical']
    require(set(online)=={'physical','state_trace','ee_sha256','action_trace'} and
            pin(online)==row['replay'] and valid(online['ee_sha256']) and
            len(states)==280 and all(map(valid,states)) and states[-1]==phys['end'] and
            pin(states)==phys['states_sha256'] and valid(phys['commands_sha256']) and phys['actuation'] is None and
            online['action_trace']==pin([v for c in calls for v in c['applied']]), 'replay or tape')
    goal = task['goal']
    require(type(distances) is list and len(distances)==2 and
            all(type(x) is int and 0<=x<=(3*256*255)**2*768 for x in distances), 'impossible distances')
    route = vision.route(goal,distances[1]<distances[0])
    expected = dict(front=initial['captures'][0]['agentview']['rgb'],distances=distances,upper=route,skill=goal)
    require(encode(expected)==encode(row['choice']), 'unexpected routing')
    info = old.feedback(calls,row['dy'],banks()[job['bank']][route]['sign'])
    require(all(c['upper']==c['skill'] for c in calls[:14]) and
            ((calls[14]['upper']==calls[14]['skill'])==(route==goal)) and
            (route!=goal or all(c['upper']==c['skill'] for c in calls)), 'nonmatched control')
    scene = atlas.SCENES[task['scene']]
    verdict = diagnose(scene,row['events'],phys,goal)
    target = atlas.inst(scene.assignments(goal)[0][0])
    first = first_grasp(row['events']['contact'],target)
    if first['correct']:
        require(phys['process']['stable_grips'][target][0]==first['tick'], 'incorrect grasp confirmation')
    return dict(**stats,**info,**verdict,first_grasp=first,upper_route=route,skill_route=goal,
                camera_pairs=28,camera_inside_packet_ns=sum(ns))


def check_start(label, initial):
    require(label in ORDER,'non-training start')
    reset.validate(initial)
    anchor = q.frozen()['starts'][label[:3]]
    require(all(encode(initial[k])==encode(anchor[k]) for k in ('captures','reset','end_after')) and
            (initial['packet']==anchor['packet'])==(label[-1]=='p'), 'different training handover')


def verify(doc, seal):
    jobs = tickets()
    require(valid(seal) and pin(doc)==seal and set(doc)=={'schema','jobs','distances','trials','starts'} and
            doc['schema']==SCHEMA and doc['jobs']==pin(jobs) and type(doc['trials']) is list and
            len(doc['trials'])==4 and set(doc['starts'])==set(ORDER) and set(doc['distances'])=={'1','2'},
            'wrong or incomplete qualification')
    scores = {}
    for j,r in zip(jobs,doc['trials'],strict=True):
        k = j['id']
        start = doc['starts'][k]
        check_start(k,start)
        scores[k] = check_motion(j,r,start,doc['distances'][j['bank']],motor.design()['requests'][k])
    for a,b in ((0,1),(2,3)):
        left,right = (doc['trials'][i] for i in (a,b))
        require(left['online']['state_trace'][:140]==right['online']['state_trace'][:140] and
                all(x['applied']==y['applied'] for x,y in zip(left['wire']['rows'][:14],right['wire']['rows'][:14],
                                                             strict=True)), 'different approach by direction')
    return dict(schema=SCHEMA,seal=seal,jobs=pin(jobs),trials=scores,passed=sum(map(passed,scores.values())),
                eligible=all(map(passed,scores.values())),held_out_score=None)


@contextmanager
def render(work, job):
    settings = paths.environment(work)
    require(all(os.environ.get(k)==settings[k] for k in (*reset.SETTINGS,'NUMBA_CACHE_DIR','MPLCONFIGDIR')) and
            all(k not in os.environ for k in ('PYOPENGL_PLATFORM','MUJOCO_EGL_DEVICE_ID','ATLAS_POLICY_DEVICE')) and
            sys.platform=='win32' and sys.version.split()[0]==reset.PROFILE['python'] and
            sys.flags.isolated and sys.flags.dont_write_bytecode, 'acquisition runtime')
    reset.sources()
    sys.path[:0] = [str(DATA), str(ROOT)]
    import native_reset as native
    s = native.bank.SCENES[job['scene']]
    meta, text = s.compile(job['layout'],job['goal'])
    require(meta['request_id']==job['request'] and meta['seed']==job['seed'] and
            sha256(text.encode()).hexdigest()==job['bddl'], 'unregistered request')
    require(native.configure(work) == reset.STACK, 'changed dependencies')
    import mujoco
    import robosuite
    require(not robosuite.macros.MUJOCO_GPU_RENDERING, 'unexpected EGL')
    path = work/'generated.bddl'
    with path.open('xb') as out:
        out.write(text.encode())
    env = native.engine(path, meta['seed'])
    try:
        state = native.observe(env, s, meta['seed'])
        checks = dict(stable=native.passed(state), state_equal=reset.state_digest(env)==state['end'],
                      predicates=env.env.parsed_problem['goal_state']==meta['predicates'],
                      historical=encode(state)==encode(job['state']))
        save(work/'checks.json',dict(checks=checks,state=state))
        require(all(checks.values()), 'handover failed: '+str([k for k,v in checks.items() if not v]))
        with mujoco.Renderer(env.sim.model._model, height=256, width=256) as renderer:
            shots, packets = [], []
            for _ in range(2):
                fresh, stats = reset.capture(renderer,env,env.env._get_observations())
                shots.append(stats)
                packets.append(oc.observe(meta['instruction'],fresh))
                require(reset.state_digest(env)==state['end'], 'read changed state')
            require(packets[0]==packets[1] and any((work/'numba').rglob('*.nbi')), 'packet drift or missing JIT')
            row = dict(reset=state,captures=shots,packet=packets[0].digest(),end_after=state['end'])
            reset.validate(row)
            yield row, env, renderer, fresh, packets[0].front
    finally:
        env.close()


def training_distances(training):
    model = q.learner(training)
    result = {}
    for key in ('140','240'):
        frame = q.train.checked_rgb(training/key,q.frozen()['starts'][key],key)
        result[key[0]] = model.distances(frame)
    return result


def arm(root, spec, job, task, phase, check, source, training):
    unit = root/job['id']
    require(read(root/'reserved.json')==spec and read(unit/'issued.json')==job, 'not issued')
    require(task['target']==job['id'][0] and task['instruction']==job['registration']['instruction'], 'wrong task')
    work = unit/phase
    if phase=='replay':
        require((unit/'online/result.json').is_file() and (root/(job['key']+'.spent')).is_file(), 'missing online')
    else:
        require(phase=='online','unexpected phase')
        model = q.learner(training)
        params = restore(job['bank'],source)
    work.mkdir(exist_ok=False)
    save(work/'entered.json',dict(key=job['key'],phase=phase))
    with render(work,task) as (initial,env,renderer,fresh,_):
        check(initial)
        save(work/'start.json',initial)
        import vla_diag_atlas_session as sim
        trial = sim.Trial(task['scene'],task['layout'],task['goal'])
        require(pin(trial.prompt)==task['instruction'],'unexpected task')
        if phase=='online':
            result = live.control(work,job,env,renderer,fresh,sim,trial,params,model)
        else:
            result = live.acquisition.replay(work,env,sim,trial)
            require(encode(live.offsets(read(work/'positions.json')))==encode(read(unit/'online/dy.json')),
                    'replay hand history')
    save(work/'result.json',result)


def acquire(root, spec, job, script, source, training):
    name = job['id']
    folder = root/name
    folder.mkdir(exist_ok=False)
    save(folder/'issued.json',job)
    for phase in ('online','replay'):
        with (folder/(phase+'.log')).open('xb') as log:
            subprocess.run([sys.executable,'-B','-I',str(script),'--child',str(root),'--ticket',name,
                            '--phase',phase,'--source',str(source),'--training',str(training),'--pin',pin(spec)],
                           env=paths.environment(folder/phase),stdout=log,stderr=subprocess.STDOUT,timeout=360,check=True)
        print(name,phase,'closed',flush=True)
    return collect(root,job)


def collect(root,job):
    on,off = (root/job['id']/p for p in ('online','replay'))
    initial = read(on/'start.json')
    require(encode(initial)==encode(read(off/'start.json')) and read(root/(job['key']+'.spent'))==
            dict(key=job['key'],plan=pin(job['registration']),arm=job['arm']), 'unknown key or handover')
    return initial,dict(id=job['id'],start=pin(initial),choice=read(on/'choice.json'),wire=read(on/'wire.json'),
                        camera_ns=read(on/'charges.json'),events=read(on/'events.json'),dy=read(on/'dy.json'),
                        online=read(on/'result.json'),replay=pin(read(off/'result.json')))


def seal(root, doc, verifier):
    token = pin(doc)
    report = verifier(doc,token)
    with (root/'physical.json.gz').open('xb') as f:
        f.write(gzip.compress(encode(doc)+b'\n',mtime=0))
    save(root/'card.json',report)
    print('verified all',token,flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--verify',type=Path)
    mode.add_argument('--check',type=Path)
    mode.add_argument('--measure',type=Path)
    mode.add_argument('--child',type=Path,help=argparse.SUPPRESS)
    cli.add_argument('--source',type=Path)
    cli.add_argument('--training',type=Path)
    cli.add_argument('--pin',required=True)
    cli.add_argument('--ticket',choices=ORDER)
    cli.add_argument('--phase',choices=('online','replay'))
    args = cli.parse_args()
    if args.verify:
        print(encode(verify(load(args.verify),args.pin)).decode())
        return
    spec = contract()
    require(args.source and args.training and args.pin==pin(spec) and sys.version.split()[0]==reset.PROFILE['python']
            and sys.platform=='win32' and sys.flags.isolated and sys.flags.dont_write_bytecode,'unregistered request')
    source,training = args.source.resolve(),args.training.resolve()
    if args.child:
        require(args.ticket in ORDER and args.phase, 'not a gate trial')
        j, = [item for item in spec['jobs'] if item['id']==args.ticket]
        task = motor.design()['requests'][args.ticket]
        require(task['gate'] is True and task['target']==j['bank'], 'training only')
        arm(args.child.resolve(),spec,j,task,args.phase,lambda r:check_start(j['id'],r),source,training)
        return
    root = (args.measure or args.check).resolve()
    live.check_paths(root,spec)
    for key in ('1','2'):
        restore(key,source)
    distances = training_distances(training)
    if args.check:
        print(pin(spec),pin(spec['jobs']),pin(distances))
        return
    root.mkdir(mode=0o700,exist_ok=False)
    save(root/'reserved.json',spec)
    doc = dict(schema=SCHEMA,jobs=pin(spec['jobs']),starts={},trials=[],distances=distances)
    for j in spec['jobs']:
        key = j['id']
        start,row = acquire(root,spec,j,Path(__file__).resolve(),source,training)
        check_start(key,start)
        check_motion(j,row,start,distances[j['bank']],motor.design()['requests'][key])
        doc['starts'][key] = start
        doc['trials'].append(row)
    seal(root,doc,verify)


if __name__=='__main__':
    main()
