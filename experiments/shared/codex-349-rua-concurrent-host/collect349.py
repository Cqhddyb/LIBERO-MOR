"""Single-use simultaneous host probe. Only --check may run without a new authorization."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
from time import perf_counter_ns, sleep

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read349 as audit
from read349 import HERE, LABELS, parallel, oc, one, rb, read, require, encode, save, pin
import collect_readbacks333 as previous
from collect_readbacks333 import reset, paths
import open_pipes333 as pipes


def name(job):
    return job['mode'][0]+str(job['lane'])


def check(root):
    previous.runtime()
    require(root.parent.is_dir() and not root.exists() and not root.is_symlink(), 'fresh directory required')
    plan = audit.plan()
    require(encode(plan)==encode(read(HERE/'plan.json')), 'unregistered equipment')
    for j in parallel.jobs(plan):
        paths.environment(root/name(j))
    return plan


class Source:
    def __init__(self, episode, env, renderer, initial, epoch):
        self.episode, self.env, self.renderer = episode, env, renderer
        self.raw, self.epoch, self.tick = initial, epoch, 0
        self.history, self.spans = [], []
        self.t0 = float(env.sim.data._data.time)
        require(not env.env.use_camera_obs,'implicit rendering')

    def position(self):
        elapsed = float(self.env.sim.data._data.time)-self.t0
        require(abs(elapsed-self.tick/20)<1e-7, 'not one 20 Hz step')
        return one.Stamp(self.episode,self.tick,reset.state_digest(self.env))

    def proprio(self):
        return {k:self.raw[k] for k in oc.INPUTS[2:]}

    def capture(self):
        stamp = self.position()
        require(self.tick==10*len(self.spans)<280,'wrong frame time')
        self.spans.append([perf_counter_ns()-self.epoch])
        fresh, stats = reset.capture(self.renderer,self.env,self.raw)
        require(self.position()==stamp and all(x['std']>1 for x in stats.values()) and
                len({x['rgb'] for x in stats.values()})==2,'bad capture')
        return tuple(one.Image(camera,stamp,fresh[key]) for camera,key in zip(one.VIEWS,oc.INPUTS[:2],strict=True))

    def step(self, command):
        self.raw,_,_,_ = self.env.env.step(command)
        self.tick += 1
        require(not any(k in self.raw for k in oc.INPUTS[:2]),'implicit camera')
        self.history.append(self.position().state)
        if self.tick%10==0:
            self.spans[-1].append(perf_counter_ns()-self.epoch)


def acquire(job, root, work, spec, env, renderer, epoch):
    lane = spec['lanes'][job['lane']]
    nonce = secrets.token_hex(32)
    episode = pin([job['key'],nonce])
    _, initial = previous.take(env,renderer,lane['text'],None,None,lane['end'],2)
    require(any((work/'numba').rglob('*.nbi')), 'missing compiled cache')
    src = Source(episode,env,renderer,initial,epoch)
    (work/'ready').touch(exist_ok=False)
    if job['mode']=='parallel':
        deadline = perf_counter_ns()+90_000_000_000
        ready = [root/('p'+str(i))/'ready' for i in range(len(LABELS))]
        while not all(p.is_file() for p in ready):
            require(perf_counter_ns()<deadline, 'peer did not reach handover')
            sleep(.01)
    worker = [sys.executable,'-B','-I',str(HERE/'probe349.py')]
    try:
        tape, wire, record = one.execute_pipes(root,job['reg'],spec['arm'],lane['text'],episode,src,
                                               worker+['upper'],worker+['skill'])
    except (oc.Interrupted,pipes.BadExit) as exc:
        save(work/'interrupted.json',exc.record)
        raise
    require(src.tick==280 and record['states']==[lane['end']]+src.history and
            oc._fingerprints(tape)==[f for q in wire['rows'] for f in q['applied']], 'physical history drift')
    result = dict(key=job['key'],nonce=nonce,wire=wire,record=record,spans=src.spans)
    audit.check_job(spec,job,result)
    return result


def child(work, seal):
    repo = previous.runtime()
    spec = audit.plan()
    root = work.parent
    info = read(root/'reserved.json')
    require(pin(spec)==seal and info['plan']==seal and encode(spec)==encode(read(HERE/'plan.json')),
            'not authorized')
    job, = (j for j in parallel.jobs(spec) if name(j)==work.name)
    require(encode(job)==encode(read(work/'issued.json')) and {p.name for p in work.iterdir()}=={'issued.json'},
            'not newly issued')
    save(work/'started.json',dict(key=job['key']))
    expected = paths.environment(work)
    require(all(os.environ.get(k)==expected[k] for k in (*reset.SETTINGS,'NUMBA_CACHE_DIR','MPLCONFIGDIR'))
            and all(k not in os.environ for k in ('PYOPENGL_PLATFORM','MUJOCO_EGL_DEVICE_ID','ATLAS_POLICY_DEVICE')),
            'wrong environment')
    sys.path[:0] = [str(repo/'experiments/shared/codex-031-atlas'),str(repo/'scripts'),str(repo)]
    import native_reset as native
    require(native.configure(work)==reset.STACK,'stack mismatch')
    import mujoco
    import robosuite
    require(not robosuite.macros.MUJOCO_GPU_RENDERING,'unexpected EGL')
    task, ref = rb.anchors()[LABELS[job['lane']]]
    scene = native.bank.SCENES[task['scene']]
    meta, text = scene.compile(task['layout'],'ap')
    path = work/'generated.bddl'
    with path.open('xb') as f:
        f.write(text.encode())
    env = native.engine(path,task['seed'])
    try:
        state = native.observe(env,scene,task['seed'])
        require(native.passed(state) and encode(state)==encode(ref['reset']) and
                reset.state_digest(env)==state['end'] and env.env.parsed_problem['goal_state']==meta['predicates'],
                'invalid handover')
        with mujoco.Renderer(env.sim.model._model,height=256,width=256) as renderer:
            row = acquire(job,root,work,spec,env,renderer,info['epoch'])
    finally:
        env.close()
    save(work/'run.json',row)


def reserve(root,seal):
    spec = check(root)
    require(pin(spec)==seal and shutil.disk_usage(root.parent).free>512*2**20 and
            shutil.disk_usage(HERE).free>250*2**20, 'identity or disk space')
    root.mkdir(exist_ok=False)
    save(root/'reserved.json',dict(plan=seal,epoch=perf_counter_ns()))

    def run(job):
        require(shutil.disk_usage(root).free>400*2**20 and shutil.disk_usage(HERE).free>180*2**20,'low space')
        work = root/name(job)
        work.mkdir(exist_ok=False)
        save(work/'issued.json',job)
        with (root/(name(job)+'.log')).open('xb') as stream:
            subprocess.run([sys.executable,'-B','-I',str(Path(__file__).resolve()),'--child',str(work),'--pin',seal],
                           env=paths.environment(work), check=True,timeout=300, stdout=stream,stderr=subprocess.STDOUT)
        row = read(work/'run.json')
        audit.check_job(spec,job,row)
        spent = read(root/(job['key']+'.spent'))
        require(spent==dict(arm=spec['arm'],key=job['key'],plan=pin(job['reg'])),'wrong execution lock')
        save(work/'closed.json',dict(receipt=pin(row)))
        print('closed',name(job),pin(row),flush=True)
        return row

    roster = parallel.jobs(spec)
    n = len(LABELS)
    runs = [run(j) for j in roster[:n]]
    with ThreadPoolExecutor(max_workers=n) as pool:
        runs.extend(pool.map(run,roster[n:]))
    doc = dict(plan=seal,runs=runs)
    with (root/'host.json.gz').open('xb') as f:
        f.write(gzip.compress(encode(doc)+b'\n',mtime=0))
    card = audit.verify(doc,pin(doc))
    save(root/'card.json',card)
    print('closed all',pin(doc),pin(card),card['matched'],flush=True)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    opts = cli.add_mutually_exclusive_group(required=True)
    opts.add_argument('--check',type=Path)
    opts.add_argument('--issue',type=Path)
    opts.add_argument('--child',type=Path,help=argparse.SUPPRESS)
    cli.add_argument('--pin')
    args = cli.parse_args()
    if args.check:
        print(pin(check(args.check.resolve())))
    elif args.issue:
        reserve(args.issue.resolve(),args.pin)
    else:
        child(args.child.resolve(),args.pin)
