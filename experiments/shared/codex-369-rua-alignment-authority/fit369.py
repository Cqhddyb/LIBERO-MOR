"""Fit from the development surfaces ONLY; verify every demonstration and initial capture."""
from contextlib import contextmanager
from functools import lru_cache
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PREV = HERE.parent/'codex-367-atlas-depth-alignment'
sys.path[:0] = [str(HERE),str(PREV)]
import policy369 as policy
from policy369 import enc, need, sha
import tail367 as old
from plan367 import pin, read, save, task, ROOT, valid
import run367 as sim

MAIN = tuple(i for i in range(24) if i!=10)
TRAIN = MAIN+tuple(range(72,96))
TEST = tuple(i for i in range(24,48) if i!=46)
LEDGER = '9e145e3583132e3bb3d4555c085a19ed8872ef4f142ce680fb12c68dc05bc356'
WEIGHTS = HERE.parent/'codex-030-benchmark-execution/router8_pin.json'


@lru_cache(None)
def source():
    docs = old.originals()+read(PREV/'tail-11-95.json.gz')
    need(pin(docs)==LEDGER and len(set(TEST+TRAIN))==70,'archive or split drift')
    for i in TRAIN+TEST:
        need(old.recount(docs[i],i)['status']=='paired','ineligible start')
    return docs


def label(i,j):
    job = task.generate(i,j)[0]
    name = job['semantic'][0]
    x,y,_ = job['zones_mm']['slot_'+name]
    t = policy.TARGETS.index(task.atlas.label(name))
    return 4*t + 2*(y>0) + (x>-125)


def specification():
    docs = source()
    groups = [[] for _ in range(16)]
    for i in TRAIN:
        for j in (0,1):
            groups[label(i,j)].append([i,j,docs[i]['arms'][j]['motion']['commands']])
    need(min(sum(i in MAIN for i,j,h in g) for g in groups)>=2,'insufficient examples')
    return dict(protocol='alignment-one-look-training-v1',parent=LEDGER,main=list(MAIN),train=list(TRAIN),
                test=list(TEST),groups=groups,inputs=[front(i) for i in MAIN],sources={f.name:file_sha(f)
                for f in (Path(__file__),HERE/'policy369.py',HERE/'brain369.py',PREV/'tail367.py')},
                model=pin(json.loads(WEIGHTS.read_bytes())))


def file_sha(f):
    return sha(f.read_bytes().replace(b'\r\n',b'\n'))


def front(i):
    a,b = source()[i]['screens']
    need(a['rgb']['agentview']==b['rgb']['agentview'],'unmatched reference')
    return a['rgb']['agentview']


def initialize(root):
    os.environ.update(sim.platform.environment(root))
    for k in ('MUJOCO_EGL_DEVICE_ID','PYOPENGL_PLATFORM','ATLAS_POLICY_DEVICE'):
        os.environ.pop(k,None)
    sim.initialize(root,old.PLAN)


@contextmanager
def scene(folder,i,j,replay=False):
    from run213 import Monitor,engine
    job,text = task.generate(i,j)
    path = folder/'task.bddl'
    if not replay:
        with path.open('xb') as f:
            f.write(text.encode())
    need(sha(path.read_bytes())==job['bddl'],'task drift')
    env = engine(path,job['seed'])
    try:
        need(not env.env.use_camera_obs and env.env.action_dim==7,'unregistered sensor or action')
        sim.check_spec(job,env.env.parsed_problem)
        m = Monitor(env,job)
        raw,start = m.reset()
        dx,dy = m.origin[1,:2]-m.origin[0,:2]
        start.update(end=m.state(),gap_um=round(float(dx)*1e6),side_um=round(abs(float(dy))*1e6))
        need(enc(start)==enc(source()[i]['screens'][j]['start']),'changed physical reset')
        yield m,job['instruction'],start,raw
    finally:
        env.close()


def capture(r,m,i):
    before = m.state()
    r.update_scene(m.d,camera='agentview')
    x = r.render().copy()
    need(m.state()==before and x.shape==(256,256,3) and str(x.dtype)=='uint8' and
         sha(x.tobytes())==front(i),'front mismatch or physical clock drift')
    return x.tobytes()


def demo(base,i,j,digest):
    import numpy as np
    need(i in TRAIN,'not a development start')
    phase = 'pilot' if i<4 else ('rest' if i<10 else 'tail')
    key = source()[i]['arms'][j]['key']
    p = base/f'MOR-367-{phase}-{old.PLAN[:12]}'/str(i)/key/'actions.npy'
    a = np.load(p,allow_pickle=False)
    need(a.dtype==np.float32 and a.shape==(280,7) and sha(a.tobytes())==digest,'demo drift')
    return a


def fit(base):
    spec = specification()
    need(enc(spec)==enc(read(HERE/'fit-plan.json')) and not (HERE/'fit.json').exists() and
         base.is_dir() and not base.is_relative_to(ROOT),'closed or changed plan')
    root = base/('MOR-369-fit-'+pin(spec)[:12])
    root.mkdir(exist_ok=False)
    save(root/'reserved.json',spec)
    initialize(root)
    import numpy as np
    import mujoco as mj
    arrays = [[demo(base,*x) for x in g] for g in spec['groups']]
    motor = np.stack([np.mean(a,axis=0,dtype=np.float64) for a in arrays]).astype('<f4')
    need(motor.shape==(16,280,7) and np.max(abs(motor))<=1,'invalid commands')
    images = {}
    for i in MAIN:
        folder = root/str(i)
        folder.mkdir()
        save(folder/'issued.spent',[pin(spec),i,front(i)])
        with scene(folder,i,0) as (m,text,_,_),mj.Renderer(m.m,height=256,width=256) as r:
            data = capture(r,m,i)
            images[i] = policy.features(data)
            with (folder/'train.rgb').open('xb') as f:
                f.write(data)
        print('matched main',i,flush=True)
    templates = np.stack([np.mean([images[i] for i,j,h in g if i in MAIN],axis=0)
                          for g in spec['groups']]).astype('<f8')
    for name,a in [('motor',motor),('centroids',templates)]:
        with (root/(name+'.bin')).open('xb') as f:
            f.write(a.tobytes())
    result = dict(fit_plan=pin(spec),motor=sha(motor.tobytes()),centroids=sha(templates.tobytes()),
                  heads=[sha(a.tobytes()) for a in motor],support=[len(g) for g in arrays],
                  main_support=[sum(i in MAIN for i,j,h in g) for g in spec['groups']])
    need(len(set(result['heads']))==16 and enc(spec)==enc(specification()),'collapsed fit or changed source')
    save(root/'fit.json',result)
    print('fit',pin(result),result['support'],result['main_support'])


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        save(HERE/'fit-plan.json',specification())
        print('fit plan',pin(specification()))
    elif sys.argv[1:2]==['--fit']:
        fit(Path(sys.argv[2]).resolve())
    else:
        need(enc(specification())==enc(read(HERE/'fit-plan.json')),'source drift')
        print('fit plan',pin(specification()))
