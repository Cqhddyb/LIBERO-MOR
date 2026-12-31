"""Isolated physical transport test on two committed action sequences, not a task runner."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from hashlib import sha256
import multiprocessing as mp
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import read368 as audit
from read368 import HERE, N, ORDER, PLAN, digest, encode, host, need, read, save, task
import run367 as sim


@contextmanager
def scene(folder, j, replay):
    from run213 import Monitor, engine
    job, text = task.generate(0, j)
    path = folder/'task.bddl'
    if not replay:
        with path.open('xb') as f:
            f.write(text.encode())
    need(digest(path.read_bytes()) == job['bddl'], 'BDDL drift')
    env = engine(path, job['seed'])
    try:
        need(not env.env.use_camera_obs and env.env.action_dim == 7, 'unregistered action or image device')
        sim.check_spec(job, env.env.parsed_problem)
        m = Monitor(env, job)
        _, reset = m.reset()
        dx, dy = m.origin[1, :2]-m.origin[0, :2]
        reset.update(end=m.state(), gap_um=round(float(dx)*1e6), side_um=round(abs(float(dy))*1e6))
        need(encode(reset) == encode(audit.start()), 'not the registered settled state')
        yield m, job['instruction']
    finally:
        env.close()


class HostIO:
    def __init__(self, monitor, renderer, j):
        self.m, self.renderer = monitor, renderer
        self.states, self.rows, self.actions = [], [], []
        self.raw = sha256()
        self.expected = audit.original(j)
        self.reads = 0

    def capture(self, t):
        import numpy as np
        need(len(self.states) == t == self.reads, 'out of order or repeated read')
        before = self.m.state()
        started = host.now()
        self.renderer.update_scene(self.m.d, camera='agentview')
        image = self.renderer.render().copy()
        pixels = image.tobytes()
        cost = host.now()-started
        self.reads += 1
        need(image.shape == (256,256,3) and image.dtype == np.uint8 and image.std() > 1 and
             self.m.state() == before, 'invalid capture or state advanced')
        return pixels, cost

    def advance(self, t, raw):
        import numpy as np
        m = self.m
        need(t == len(self.actions) and self.reads == t+1, 'stale or missing dispatch')
        command = np.frombuffer(raw,dtype='<f4').copy()
        need(command.shape == (7,) and np.isfinite(command).all() and np.abs(command).max() <= 1, 'invalid command')
        m.env.env.step(command)
        need(abs((float(m.d.time)-m.time)*20-t-1) < 1e-6, 'off the physical clock')
        self.actions.append(command.copy())
        self.states.append(m.state())
        self.rows.append(m.signals())
        need(self.rows[-1] == self.expected['signals'][t], 'post-step measurement drift')
        for a in (m.d.xpos[m.ids], m.d.xquat[m.ids], m.d.contact.geom[:m.d.ncon],
                  m.d.contact.pos[:m.d.ncon], m.d.contact.dist[:m.d.ncon]):
            self.raw.update(a.nbytes.to_bytes(8, 'little'))
            self.raw.update(a.tobytes())
        return self.actions[-1].tobytes()

    def finish(self, key):
        import numpy as np
        tape = np.stack(self.actions).astype('<f4')
        motion = dict(key=key, start=digest(audit.start()), states=digest(self.states), raw=self.raw.hexdigest(),
                      signals=self.rows, commands=digest(tape.tobytes()),
                      sim_us=round((float(self.m.d.time)-self.m.time)*1e6))
        need(self.reads == N and encode(motion) == encode(dict(self.expected,key=key)), 'motion parity failed')
        return motion, tape


def run(folder, j, side, replay):
    import numpy as np
    key = audit.key(j,side)
    need(folder.name == key and read(folder/'issued.spent') == key, 'wrong dispatch key')
    with scene(folder, j, replay) as (m, text):
        if replay:
            need(read(folder/'replay.spent') == key, 'unknown replay')
            applied = np.load(folder/'applied.npy', allow_pickle=False)
            need(applied.dtype == np.float32 and applied.shape == (N,7) and
                 digest(applied.tobytes()) == audit.original(j)['commands'], 'tape changed')
            motion, _, ns = sim.execute(m, audit.start(), key, None, applied)
            need(encode(motion) == encode(dict(audit.original(j),key=key)), 'CPU replay mismatch')
            return os.getpid(), dict(replay=digest(motion), replay_ns=ns)
        import mujoco as mj
        native = audit.tape(folder.parent.parent, j).tobytes()
        with host.workers(folder, key, native) as procs, mj.Renderer(m.m, height=256, width=256) as renderer:
            io = HostIO(m,renderer,j)
            cell, row = host.interact(procs, audit.spec(j), key, side, text, native, io.capture, io.advance)
            motion, tape = io.finish(key)
        save(folder/'cell.json',cell)
        with (folder/'applied.npy').open('xb') as f:
            np.save(f,tape,allow_pickle=False)
        return os.getpid(), dict(row, motion=digest(motion), sim_us=motion['sim_us'])


def dispatch(base):
    need(base.is_dir() and not base.is_relative_to(host.ROOT), 'external location required')
    plan = audit.checked()
    grant = dict(plan=digest(plan), keys=[x['key'] for x in plan['cells']])
    need(encode(read(HERE/'release.json')) == encode(grant), 'physical phase closed')
    root = base/('MOR-368-'+grant['plan'][:12])
    os.environ.update(sim.platform.environment(root))
    for k in ('MUJOCO_EGL_DEVICE_ID', 'PYOPENGL_PLATFORM', 'ATLAS_POLICY_DEVICE'):
        os.environ.pop(k,None)
    sim.profile()
    for j in (0,1):
        tape = audit.tape(base,j)
        need(digest([digest(x.tobytes()) for x in tape]) == plan['wire'][j], 'original commands changed')
    root.mkdir(exist_ok=False)
    save(root/'reserved.json', grant)
    cfg = dict(max_workers=1, mp_context=mp.get_context('spawn'), initializer=sim.initialize, initargs=(root, PLAN))
    with ProcessPoolExecutor(**cfg) as primary, ProcessPoolExecutor(**cfg) as verifier:
        for j,side in ORDER:
            need(encode(plan) == encode(audit.checked()), 'contract changed')
            key = audit.key(j,side)
            path = root/key
            path.mkdir()
            save(path/'issued.spent',key)
            pid, actual = primary.submit(run,path,j,side,False).result()
            save(path/'measured.json',actual)
            save(path/'replay.spent',key)
            cpu, replay = verifier.submit(run,path,j,side,True).result()
            need(cpu != pid,'no independent process')
            row = dict(**actual,**replay)
            audit.projection(row,j,side,plan)
            save(path/'confirmed.json',row)
            print('verified',j,side,actual['wall']//1000000,'ms',flush=True)
    _, card = audit.private(root)
    save(root/'complete.json',card)
    print('sealed',card['seal'],flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('private_parent',type=Path)
    dispatch(parser.parse_args().private_parent.resolve())
