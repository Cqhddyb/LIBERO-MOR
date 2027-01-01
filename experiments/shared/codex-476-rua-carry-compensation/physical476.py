"""One-shot organizer: same three exposures in each sibling and independent no-render replay."""
from pathlib import Path
import os
import sys
from time import perf_counter_ns as clock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compensate476 as bank
from compensate476 import task, card, need, read, save, sha, canonical, digest, identities, parent
import control475 as control
from control438 import put
import vla_diag_pair_runtime as rt


def vacant(roots, keys):
    need(len(keys) == len(set(keys)) and len(set(roots)) == len(roots) and roots and
         all(p.resolve(strict=True) == p and p.is_dir() and not p.is_relative_to(bank.ROOT) for p in roots) and
         not any(os.path.lexists(p/k) for p in roots for k in ('STOP',*keys)), 'conflict, stop or unknown identity')


def run_one(folder, job, screen, replay):
    import numpy as np
    from run213 import engine
    from contextlib import ExitStack
    need(read(folder/'issued.spent') == job['key'] == folder.name and read(folder/'job.json') == job,
         'missing permanent reservation')
    key, reset_key, replay_key = identities(job['key'])
    need(read(folder.parent/reset_key/'owner') == key, 'missing reset')
    meta, text = task.generate(job['index'],job['role'])
    path = folder/'input.bddl'
    if replay is None:
        put(path, text.encode())
        raw = (folder/'sent.bin').read_bytes()
    else:
        need(read(folder.parent/replay_key/'owner') == key and read(folder/'replay.spent') == replay,
             'missing replay reservation')
        raw = (folder/'applied.bin').read_bytes()
    need(sha(raw) == job['proof']['delivered'] and sha(path.read_bytes()) == meta['bddl'] == job['bddl'] and
         meta['request'] == job['request'] and sha(raw[:146*28]) == job['proof']['prefix'], 'changed transmitter')
    tape = np.frombuffer(raw, '<f4').reshape(280,7)
    env = engine(path, meta['seed'])
    try:
        parent.ref.check_spec(meta, env.env.parsed_problem)
        need(not env.env.use_camera_obs and env.env.action_dim == 7, 'wrong actuator')
        m,start,_ = control.monitor(env,meta)
        need(canonical(start) == canonical(screen['start']) and digest(start) == job['start'], 'reset drift')
        if replay is not None:
            motion, applied, elapsed = rt.sim.execute(m,start,key,'replay',tape)
            need(digest(motion) == replay and applied.tobytes() == raw, 'independent replay drift')
            return dict(replayed=replay, replay_ns=elapsed)
        import mujoco as mj
        log, frames, prefix = [], [], []
        camera_ns = 0
        then = clock()
        with ExitStack() as stack:
            renderer = stack.enter_context(mj.Renderer(m.m,height=256,width=256))
            camera = rt.Cameras(m,renderer,start)

            def snapshot(t, name):
                nonlocal camera_ns
                need((t,name) == bank.VIEWS[len(log)], 'wrong camera schedule')
                pre = clock()
                im = camera.capture(name)
                camera_ns += clock()-pre
                need(im.shape == (256,256,3) and im.dtype == np.uint8 and im.std() > 1, 'camera error')
                log.append((t,name))
                if t:
                    frames.append(im.tobytes())

            for view in rt.sim.VIEWS:
                snapshot(0,view)
            need(canonical(camera.screen) == canonical(screen), 'first view mismatch')

            def actuate():
                for t, cmd in enumerate(tape):
                    if 0 < t <= 146:
                        prefix.append(m.state())
                    if t in (125,146):
                        snapshot(t,'agentview')
                    if t == 146:
                        snapshot(t,'robot0_eye_in_hand')
                    need(clock()-then < task.WALL_NS, 'expired before write')
                    yield cmd

            motion, applied, _ = rt.sim.execute(m,start,key,'actuate',actuate())
            wall = clock()-then
            need(len(prefix) == 146 and wall < task.WALL_NS and applied.tobytes() == raw and log == bank.VIEWS,
                 'incomplete dispatch')
        put(folder/'applied.bin',applied.tobytes())
        put(folder/'frames.bin',b''.join(frames))
        return dict(motion=motion, wall_ns=wall, camera_ns=camera_ns, views=list(map(sha,frames)),
                    prefix_states=digest(prefix), screen=digest(screen))
    finally:
        env.close()


def frames(folder, u):
    size = 256*256*3
    raw = (folder/'frames.bin').read_bytes()
    images = [raw[k:k+size] for k in range(0,len(raw),size)]
    need(len(raw) == 3*size and list(map(sha,images)) == u['views'], 'private RGB drift')
    return images


def collect(store, data):
    p, groups, tapes = data
    rows = []
    for n,j in enumerate(p['jobs']):
        k,reset,replay = identities(j['key'])
        folder = store/k
        need(folder.resolve(strict=True) == folder and read(folder/'issued.spent') == k and
             read(folder/'job.json') == j and read(store/reset/'owner') == read(store/replay/'owner') == k and
             sha((folder/'input.bddl').read_bytes()) == j['bddl'], 'unbound private row')
        a, b = read(folder/'pids.json')
        need(a != b and min(a,b) > 0, 'same replay worker')
        row = read(folder/'measured.json')
        need(digest(row['motion']) == read(folder/'replay.spent'), 'wrong replay target')
        row.update(read(folder/'verified.json'))
        g = groups[j['index']]
        src = bank.skill(store,g['units'][j['role']])
        sent, proof = card.intervene(src,j['lost'],j['patch'],received=(folder/'applied.bin').read_bytes())
        need(sent == tapes[k] == (folder/'sent.bin').read_bytes() and proof == j['proof'], 'wrong treatment')
        images = frames(folder,row)
        if n%2:
            need(images == previous, 'counterfactual observations differ')
        previous = images
        rows.append(row)
    doc = dict(plan=digest(p), units=rows)
    bank.support(p,groups,doc)
    return doc


def issue(roots, grant, guard, data):
    p, groups, tapes = data
    store = roots[0]
    need(grant['plan'] == digest(p) and p == read(bank.HERE/'plan.json') and grant['worker'] == rt.sim.locked(),
         'wrong release')
    rt.sim.profile()
    guard()
    vacant(roots,bank.keys(p))
    root = rt.reserve(store,'batch-'+digest(p))
    save(root/'launch.spent',grant)
    lane = control.Lane(store,root,p)
    try:
        for n,j in enumerate(p['jobs']):
            screen = groups[j['index']]['screens'][0]
            k, reset, replay = identities(j['key'])
            primary = lane.admit('primary')
            guard()
            vacant(roots,[k,reset,replay])
            folder = rt.reserve(store,k)
            save(folder/'issued.spent',k)
            save(folder/'job.json',j)
            put(folder/'sent.bin',tapes[k])
            save(rt.reserve(store,reset)/'owner',k)
            print('reserved',n+1,flush=True)
            pid,u = primary.submit(rt.once,p['host'],run_one,folder,j,screen,None).result(timeout=240)
            save(folder/'measured.json',u)
            need((folder/'applied.bin').read_bytes() == tapes[k], 'sent bytes differ')
            images = frames(folder,u)
            if n%2:
                need(images == previous, 'different paired RGB')
                bank.pair_check(last,u)
            previous, last = images, u
            verifier = lane.admit('verifier')
            guard()
            vacant(roots,[replay])
            save(rt.reserve(store,replay)/'owner',k)
            token = digest(u['motion'])
            save(folder/'replay.spent',token)
            other,v = verifier.submit(rt.once,p['host'],run_one,folder,j,screen,token).result(timeout=240)
            need(pid != other, 'shared process')
            save(folder/'pids.json',[pid,other])
            save(folder/'verified.json',v)
            bank.check_unit(j,dict(u,**v),screen)
            print('verified',n+1,flush=True)
    finally:
        lane.close()
    doc = collect(store,data)
    receipt = digest(doc)
    save(root/'closed.json',dict(grant=digest(grant),seal=receipt,count=len(doc['units'])))
    return receipt
