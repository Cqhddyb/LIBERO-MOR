"""Trusted local CPU runtime. Only a six-field observation crosses the policy pipes."""
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from contextlib import contextmanager, ExitStack
import gc
from hashlib import sha256
import multiprocessing as mp
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns as clock

from vla_diag_pair_host import (ROOT, SCRIPTS, VERSION, audit, canonical, digest, host_pin,
                                motion, need, pairs, read, save, sha, verify)
import run367 as sim


@contextmanager
def peer(path, expected, chunk):
    """One fresh process per episode. No user module is imported into the evaluator."""
    import numpy as np
    keys = ('SYSTEMROOT','WINDIR','COMSPEC','PATH','TEMP','TMP','LANG','LOCALAPPDATA','USERPROFILE','HOME')
    env = {k:os.environ[k] for k in keys if k in os.environ}
    env.update(CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
    cmd = [sys.executable,'-I','-B',str(SCRIPTS/'vla_diag_pair_worker.py'),str(path.resolve(strict=True)),str(chunk)]
    with TemporaryDirectory() as cwd, ThreadPoolExecutor(max_workers=1) as pool, subprocess.Popen(
            cmd,env=env,cwd=cwd,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        def exchange(packet):
            packet = os.urandom(16)+packet
            proc.stdin.write(packet)
            proc.stdin.flush()
            need(proc.stdout.read(32) == sha256(packet).digest(), 'worker exited or replied to a different observation')
            op = proc.stdout.read(1)
            if op == b'S':
                return None
            need(op == b'A', 'unrecognized reply')
            block = np.frombuffer(proc.stdout.read(chunk*28),'<f4').reshape(chunk,7)
            need(np.isfinite(block).all() and np.abs(block).max() <= 1, 'invalid OSC reply')
            return block

        def ask(packet, cut):
            start = clock()
            need(start < cut, 'expired before inference')
            response = pool.submit(exchange,packet).result(timeout=(cut-start)*1e-9)
            end = clock()
            need(start < end < cut, 'late response')
            return response,end-start

        try:
            need(pool.submit(proc.stdout.read,32).result(timeout=120).hex() == expected, 'wrong worker or startup failed')
            yield ask
            proc.stdin.close()
            need(proc.wait(timeout=15) == 0 and proc.stdout.read(1) == b'', 'worker shutdown or trailing response')
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def wire(packet):
    text = packet.text.encode('utf8')
    need(0 < len(text) <= 2048, 'wrong instruction size')
    return len(text).to_bytes(4,'little')+text+packet.front+packet.wrist+packet.state


@contextmanager
def scene(folder, s, job, replay):
    from run213 import engine, Monitor
    import read389, read398
    meta,text = pairs.TASKS[s['code']].generate(s['index'],job['side'])
    path = folder/'input.bddl'
    if not replay:
        with path.open('xb') as f:
            f.write(text.encode('utf8'))
    need(meta['request'] == job['request'] and sha(path.read_bytes()) == job['bddl'] == meta['bddl'], 'wrong BDDL')
    env = engine(path,job['seed'])
    try:
        need(not env.env.use_camera_obs and env.env.action_dim == 7, 'unexpected camera or control')
        checks = {'mover':sim.check_spec, 'order':read389.check_spec, 'reference':read398.check_spec}
        checks[s['axis']](meta,env.env.parsed_problem)
        m = Monitor(env,meta)
        obs,start = m.reset()
        if s['axis'] == 'mover':
            x,y = m.origin[1,:2]-m.origin[0,:2]
            start.update(gap_um=round(float(x)*1e6),side_um=round(abs(float(y))*1e6))
        else:
            delta = m.origin[2,:2]-m.origin[:2,:2]
            start.update(gaps_um=[round(float(v)*1e6) for v in delta[:,0]],
                         sides_um=[round(float(v)*1e6) for v in delta[:,1]])
        start['end'] = m.state()
        need(canonical(start) == canonical(s['screen']['start']), 'unmatched physical handover')
        yield m,obs,start
    finally:
        env.close()


class Cameras:
    """Use the actual first policy RGB for qualification, not a second camera draw."""
    def __init__(self, monitor, renderer, start):
        self.m, self.renderer = monitor, renderer
        self.screen = dict(start=start,rgb={})

    def capture(self, name):
        import numpy as np
        import mujoco as mj
        m, r = self.m,self.renderer
        before = m.state()
        r.update_scene(m.d,camera=name)
        rgb = r.render().copy()
        if name not in self.screen['rgb']:
            need(before == self.screen['start']['end'] and rgb.std() > 1, 'late or blank initial frame')
            self.screen['rgb'][name] = sha(rgb.tobytes())
            if name == 'agentview':
                r.enable_segmentation_rendering()
                mask = r.render().copy()
                r.disable_segmentation_rendering()
                need(mask.shape == (256,256,2) and mask.dtype == np.int32, 'wrong segmentation')
                ids = mask[:,:,0][mask[:,:,1] == int(mj.mjtObj.mjOBJ_GEOM)]
                need(ids.size and min(ids) >= 0 and max(ids) < len(m.geom), 'invalid geometry')
                owners = np.asarray(m.geom)[ids]
                self.screen.update(mask=sha(mask.tobytes()), pixels=[int((owners == i).sum()) for i in range(3)])
        need(m.state() == before, 'rendering changed the simulation')
        return rgb


def control(s, initial, step, cameras, instruction, actor, upper, skill):
    """Exactly one of the two proposals is eligible. Neither worker receives a capability."""
    import numpy as np
    from vla_diag_rua_open_control import observe
    from vla_diag_rua_fixture import FixtureCommandWindow, CommandWindow, Frames, INPUTS
    views = sim.VIEWS
    frames = Frames(cameras.capture,lambda t,c,p,rgb:rgb,version=VERSION,permissions={'rgb':views})
    window = {280:CommandWindow,560:FixtureCommandWindow}[s['ticks']]
    h,raw = actor['chunk'],initial
    blocks,applied = [],[]

    def advance(u):
        nonlocal raw
        need(u.dtype == np.float32 and u.shape == (7,), 'invalid physical input')
        applied.append(u.astype('<f4',copy=False).tobytes())
        raw = step(u.copy())
        return raw

    def packet(t):
        data = {k:raw[k] for k in INPUTS[2:]}
        for key,name in zip(INPUTS[:2],views,strict=True):
            data[key] = host.read(name,frame=t,profile='rgb')
        if t == 0:
            need(canonical(cameras.screen) == canonical(s['screen']), 'initial view or segmentation mismatch')
        return wire(observe(instruction,data))

    timestamps = []
    def timer():
        t = clock()
        if not timestamps:
            timestamps.append(t)
        return t
    host = window(instruction,initial,advance,budget=s['ticks'],frames=frames,
                  wall_ns=s['wall_limit_ns'],clock=timer)
    start, = timestamps
    cut = start+s['wall_limit_ns']
    for t in range(0,s['ticks'],h):
        obs = packet(t)
        block,upper_ns = upper(obs,cut)
        writer,skill_ns = 'direct',0
        if block is None:
            need(skill is not None, 'undeclared delegation')
            other = packet(t)
            need(obs == other, 'different observation for skill')
            writer = 'skill'
            block,skill_ns = skill(other,cut)
        need(type(block) is np.ndarray and block.shape == (h,7) and block.dtype == np.float32 and
             np.isfinite(block).all() and np.abs(block).max() <= 1, 'invalid block or recursive delegation')
        need(clock() < cut, 'expired before dispatch')
        selected = block.astype('<f4',copy=False).tobytes()
        ticket = host.issue(writer,h,frame=t)
        result = host.submit(ticket,block.tolist())
        need(result['status']=='completed' and not result['wall_reached'] and result['executed']==h and
             host.tick == t+h == len(applied) and host.status(ticket) == result, 'incomplete or expired dispatch')
        actual = b''.join(applied[t:t+h])
        need(actual == selected, 'continuous action changed in delivery')
        blocks.append(dict(at=t,packet=sha(obs),writer=writer,upper_ns=upper_ns,skill_ns=skill_ns,
                           selected=sha(selected),applied=sha(actual)))
    wall = clock()-start
    need(0 < wall < s['wall_limit_ns'], 'wall deadline reached')
    camera = dict(requests=frames.requests,captures=frames.captures,hits=frames.hits,ns=frames.wait_ns)
    return b''.join(applied),wall,dict(camera=camera,blocks=blocks,grants=host.grants)


def measure(folder,s,job,actor,upper_path,skill_path):
    import mujoco as mj
    need(read(folder/'issued.spent') == job['key'] == folder.name, 'unissued trial')
    states,contacts,rows = [],sha256(),[]
    with scene(folder,s,job,False) as (m,obs,start), ExitStack() as stack:
        def step(cmd):
            raw,_,_,_ = m.env.env.step(cmd)
            states.append(m.state())
            need(abs((float(m.d.time)-m.time)*20-len(states)) < 1e-6, 'missed physical tick')
            rows.append(m.signals())
            for a in (m.d.xpos[m.ids],m.d.xquat[m.ids],m.d.contact.geom[:m.d.ncon],
                      m.d.contact.pos[:m.d.ncon],m.d.contact.dist[:m.d.ncon]):
                contacts.update(a.nbytes.to_bytes(8,'little'))
                contacts.update(a.tobytes())
            return raw
        cameras = Cameras(m,stack.enter_context(mj.Renderer(m.m,height=256,width=256)),start)
        upper = stack.enter_context(peer(upper_path,actor['upper'],actor['chunk']))
        skill = stack.enter_context(peer(skill_path,actor['skill'],actor['chunk'])) if skill_path else None
        tape,wall,trace = control(s,obs,step,cameras,m.j['instruction'],actor,upper,skill)
        sim_us = round((float(m.d.time)-m.time)*1e6)
    with (folder/'applied.bin').open('xb') as f:
        f.write(tape)
    trace.update(states=digest(states),raw=contacts.hexdigest(),commands=sha(tape),screen=digest(cameras.screen))
    wait = sum(b['upper_ns']+b['skill_ns'] for b in trace['blocks'])
    actual = pairs.record(job,screen=cameras.screen,signals=rows,sim_us=sim_us,wall_ns=wall,wait_ns=wait)
    return actual,trace


def replay(folder,s,job,expected,chunk):
    import numpy as np
    import run389
    need(read(folder/'replay.spent') == expected and folder.name == job['key'], 'unissued replay')
    raw = (folder/'applied.bin').read_bytes()
    need(sha(raw) == expected['commands'], 'wrong action tape')
    tape = np.frombuffer(raw,'<f4').reshape(s['ticks'],7)
    with scene(folder,s,job,True) as (m,_,start):
        execute = run389.execute if s['axis'] == 'order' else sim.execute
        actual,_,ns = execute(m,start,job['key'],None,tape)
    actual.pop('halves',None)
    actual['delivered'] = [sha(part.tobytes()) for part in tape.reshape(-1,chunk,7)]
    need(digest(actual) == expected['motion'], 'independent motion disagreement')
    return dict(replayed=digest(actual),replay_ns=ns)


def once(host, fn, *args):
    need(host_pin() == host, 'worker source drift')
    gc.collect()
    try:
        return os.getpid(),fn(*args)
    finally:
        gc.collect()


def reserve(store, name):
    need(not (store/'STOP').exists(), 'manual stop requested')
    folder = store/name
    folder.mkdir(exist_ok=False)
    return folder


def dispatch(cat, plan, pin, store, upper, skill):
    store = store.resolve(strict=True)
    need(store.is_dir() and not store.is_relative_to(ROOT), 'need a private organizer-owned store outside Git')
    os.environ.update(sim.platform.environment(store))
    for k in ('MUJOCO_EGL_DEVICE_ID','PYOPENGL_PLATFORM','ATLAS_POLICY_DEVICE'):
        os.environ.pop(k,None)
    sim.profile()
    jobs = plan['registration']['jobs']
    need(all(not (store/j['key']).exists() for j in jobs), 'already issued key; never retry a subset')
    batch = reserve(store,'batch-'+pin)
    save(batch/'plan.json',plan)
    starts = {s['id']:s for s in pairs.select(cat,plan['ids'])}
    ledger = dict(registration=plan['registration'],records=[])
    evidence = dict(plan=pin,ledger=ledger,traces=[])
    opts = dict(max_workers=1,mp_context=mp.get_context('spawn'),initializer=sim.initialize,
                initargs=(batch,sim.locked()))
    with ProcessPoolExecutor(**opts) as primary, ProcessPoolExecutor(**opts) as verifier:
        for j in jobs:
            s = starts[j['pair']]
            folder = reserve(store,j['key'])
            save(folder/'issued.spent',j['key'])
            args = (folder,s,j)
            one,(row,trace) = primary.submit(once,plan['host'],measure,*args,plan['actor'],upper,skill).result()
            save(folder/'measured.json',dict(record=row,trace=trace))
            token = dict(commands=trace['commands'],motion=digest(motion(s,row,trace)))
            need(not (store/'STOP').exists(),'stopped before replay')
            save(folder/'replay.spent',token)
            two,confirmation = verifier.submit(once,plan['host'],replay,*args,token,plan['actor']['chunk']).result()
            need(one != two,'same verifier')
            trace.update(confirmation)
            audit(s,plan['actor'],row,trace)
            save(folder/'trace.json',trace)
            ledger['records'].append(row)
            evidence['traces'].append(trace)
            print('verified',j['pair'],j['side'],len(row['signals']),flush=True)
    seal = digest(evidence)
    result = verify(cat,plan,pin,evidence,seal)
    save(batch/'receipts.json',ledger)
    save(batch/'evidence.json',evidence)
    save(batch/'result.json',result)
    print(canonical(dict(pin=pin,seal=seal,ledger=digest(ledger),summary=result['transport'])))
