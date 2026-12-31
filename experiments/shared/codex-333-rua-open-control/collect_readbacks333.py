"""Single-use acquisition for a *host* test, without upper, skill or endpoint judge.

Only --check is a preflight. --measure requires an organizer-authorized new
folder and plan hash. Never restart, continue or pick one of the two renders.
"""
import argparse
import gzip
from hashlib import sha256
from importlib.metadata import version
import os
from pathlib import Path
import shutil
import subprocess
import sys
from time import perf_counter_ns

sys.path.insert(0,str(Path(__file__).resolve().parent))
import reset333 as reset
import reset_j2_333 as paths
import readbacks333 as rb
from readbacks333 import encode, oc, pc, pin, read, require, save


def runtime():
    root = reset.sources()
    require(sys.platform=='win32' and sys.flags.isolated and sys.flags.dont_write_bytecode and
            sys.version.split()[0]==reset.PROFILE['python'] and rb.np.__version__==reset.STACK['numpy']
            and all(version(name)==v for name,v in reset.STACK.items()),'wrong runtime')
    return root


def preflight(root):
    runtime()
    require(root.parent.is_dir() and not root.exists() and not root.is_symlink(),'require a new reservation')
    spec = rb.plan()
    for j in spec['jobs']:
        paths.environment(root/j['id'])
    return spec


def take(env, renderer, text, raw, tick, before, n):
    """Warmups query the sensor twice. Runtime duplicates reuse its frozen reading."""
    packets, samples = [], []
    for _ in range(n):
        require(reset.state_digest(env)==before,'state changed before read')
        if tick is None:
            raw = env.env._get_observations()
        start = perf_counter_ns()
        fresh, stats = reset.capture(renderer,env,raw)
        elapsed = perf_counter_ns()-start
        require(reset.state_digest(env)==before and all(1 < s['std'] <= 127.5 for s in stats.values())
                and len({s['rgb'] for s in stats.values()})==2,'invalid read or changed dynamics')
        p = oc.observe(text,fresh)
        parts = pc.parts(p)
        require([parts[k] for k in ('front','wrist')]==[stats[k]['rgb'] for k in reset.VIEWS], 'wrong RGB source')
        packets.append(p)
        samples.append(dict(packet=p.digest(),channels=parts,camera_ns=elapsed))
    delta = None
    if n==2:
        delta = {k:rb.pixels(getattr(packets[0],k),getattr(packets[1],k)) for k in ('front','wrist')}
    return dict(samples=samples,delta=delta,tick=tick,state=before),raw


def move(env,renderer,job,text,state,work):
    before = state['end']
    warm, raw = take(env,renderer,text,None,None,before,2)
    require(any((work/'numba').rglob('*.nbi')), 'missing compiled specializations')
    commands = rb.exercise()
    trace, calls, applied = [], [], sha256()
    clock = env.sim.data._data
    t0 = float(clock.time)
    start = perf_counter_ns()
    for i,command in enumerate(commands):
        if i%10==0:
            capture,_ = take(env,renderer,text,raw,i,before,job['reads'])
            calls.append(capture)
        applied.update(command.tobytes())
        raw, _, _, _ = env.env.step(command.copy())
        before = reset.state_digest(env)
        trace.append(before)
        require(abs(float(clock.time)-t0-(i+1)/20)<1e-7, 'not a single physical control tick')
    wall = perf_counter_ns()-start
    return dict(key=job['key'],reset=pin(state),command=applied.hexdigest(),states=trace,warm=warm,
                calls=calls,wall_ns=wall,sim_ns=len(trace)*oc.STEP_NS)


def child(work,seal):
    root = runtime()
    spec = rb.plan()
    require(pin(spec)==seal and read(work.parent/'reserved.json')==spec,'not this reservation')
    job = next(j for j in spec['jobs'] if j['id']==work.name)
    require({p.name for p in work.iterdir()}=={'issued.json'} and read(work/'issued.json')==job, 'not freshly issued')
    save(work/'started.json',dict(key=job['key']))
    expected = paths.environment(work)
    require(all(os.environ.get(k)==expected[k] for k in (*reset.SETTINGS,'NUMBA_CACHE_DIR','MPLCONFIGDIR')) and
            all(k not in os.environ for k in ('PYOPENGL_PLATFORM','MUJOCO_EGL_DEVICE_ID','ATLAS_POLICY_DEVICE')),
            'wrong child environment')
    sys.path[:0] = [str(root/'experiments/shared/codex-031-atlas'),str(root/'scripts'),str(root)]
    import native_reset as native
    require(native.configure(work)==reset.STACK,'changed stack')
    import mujoco
    import robosuite
    require(not robosuite.macros.MUJOCO_GPU_RENDERING,'unexpected EGL')
    task, ref = rb.anchors()[job['label']]
    scene = native.bank.SCENES[task['scene']]
    meta,text = scene.compile(task['layout'],'ap')
    require(meta['seed']==job['seed'] and sha256(text.encode()).hexdigest()==task['bddl'] and
            sha256(meta['instruction'].encode()).hexdigest()==job['instruction'],'wrong task')
    path = work/'generated.bddl'
    with path.open('xb') as out:
        out.write(text.encode())
    env = native.engine(path,job['seed'])
    try:
        state = native.observe(env,scene,job['seed'])
        require(native.passed(state) and encode(state)==encode(ref['reset']) and
                reset.state_digest(env)==state['end'] and env.env.parsed_problem['goal_state']==meta['predicates'],
                'invalid physical handover')
        with mujoco.Renderer(env.sim.model._model,height=256,width=256) as renderer:
            row = move(env,renderer,job,meta['instruction'],state,work)
    finally:
        env.close()
    rb.validate(job,row)
    save(work/'run.json',row)


def measure(root,seal):
    spec = preflight(root)
    require(pin(spec)==seal and shutil.disk_usage(root.parent).free>192*2**20,'not authorized or insufficient space')
    root.mkdir(exist_ok=False)
    save(root/'reserved.json',spec)
    trials, traces = [], {}
    for job in spec['jobs']:
        require(shutil.disk_usage(root).free>128*2**20,'low space; stop')
        work = root/job['id']
        work.mkdir(exist_ok=False)
        save(work/'issued.json',job)
        with (root/(job['id']+'.log')).open('xb') as log:
            subprocess.run([sys.executable,'-B','-I',str(Path(__file__).resolve()),'--child',str(work),'--pin',seal],
                           env=paths.environment(work),stdout=log,stderr=subprocess.STDOUT,check=True,timeout=240)
        row = read(work/'run.json')
        rb.validate(job,row)
        require(traces.setdefault(job['label'],row['states'])==row['states'],'physical history drift')
        save(work/'closed.json',dict(run=pin(row)))
        trials.append(row)
        print(job['id'],pin(row),flush=True)
    doc = dict(plan=seal,trials=trials)
    report = rb.verify(doc,pin(doc))
    with (root/'readbacks.json.gz').open('xb') as out:
        out.write(gzip.compress(encode(doc)+b'\n',mtime=0))
    save(root/'readbacks-card.json',report)
    print('complete',pin(doc),pin(report),flush=True)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    either = cli.add_mutually_exclusive_group(required=True)
    either.add_argument('--check',type=Path)
    either.add_argument('--measure',type=Path)
    either.add_argument('--child',type=Path,help=argparse.SUPPRESS)
    cli.add_argument('--pin')
    args = cli.parse_args()
    if args.check:
        require(args.pin is None,'check only')
        p = preflight(args.check.resolve())
        print(pin(p),p['command'],len(p['jobs']),p['code'])
    elif args.measure:
        measure(args.measure.resolve(),args.pin)
    else:
        child(args.child.resolve(),args.pin)
