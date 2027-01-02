"""Single-use organizer. Stop at tick 146 of this scene, then act in that same scene.

Only RGB, a quantized hand displacement and task text cross the model boundary.
The shadow question is outside the live wall clock, after the live worker returns.
The second reset measures the opposite action, never the chosen one again.
"""
from hashlib import sha256
import os
from pathlib import Path
import sys
from time import perf_counter_ns as now, sleep

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan492 as plan
from plan492 import base, task, tool, digest, read, canonical, save, sha, need, valid
sys.path.insert(0, str(base.HERE))
import physical476 as old
from physical476 import control, put, rt, vacant, identities


def check_hand(hand):
    need(set(hand) == {'views','um','observations','prefix_states','prefix_commands'} and
         type(hand['views']) is list and len(set(hand['views'])) == len(hand['views']) == 3 and
         all(valid(v) for v in [*hand['views'],hand['observations'],hand['prefix_states'],hand['prefix_commands']])
         and type(hand['um']) is int and 0 <= hand['um'] <= 28_284_272, 'bad observation receipt')


def handoff(folder, row):
    hand = read(folder/'hand.json')
    check_hand(hand)
    frames = old.frames(folder,hand)
    samples = (folder/'eef.bin').read_bytes()
    need(hand['observations'] == sha(samples) and tool.hand_um(samples) == hand['um'] and
         all(hand['prefix_commands'] == j['proof']['prefix'] for j in row['branches']), 'different observation')
    return hand, frames


def stopped(store,box):
    return any(os.path.lexists(k/'STOP') for k in (store,box,box.parent,plan.HERE))


def decision(box, row, hand):
    turn = read(box/'live.json')
    need(read(box/'go') == digest([row, hand, turn]), 'unbound decision')
    return plan.verify_turn(row,hand,True,turn,dict(header=set(),packet=set(),key=set()))


def ask(store, box, row, hand, frames, proprio, deadline):
    put(box/'frames.bin',b''.join(frames))
    put(box/'eef.bin',proprio)
    save(box/'hand.json',hand)
    (box/'ready').touch(exist_ok=False)
    while not (box/'answered').is_file():
        need(not stopped(store,box) and now() < deadline, 'halted or missing decision')
        sleep(.005)
    choice = decision(box,row,hand)
    need(not stopped(store,box) and now() < deadline, 'late answer')
    return choice


def branch_tapes(store, row):
    tapes = []
    for j in row['branches']:
        k,reset,_ = identities(j['key'])
        d = store/k
        tape = (d/'sent.bin').read_bytes()
        need(read(d/'issued.spent') == read(store/reset/'owner') == k and read(d/'job.json') == j
             and sha(tape) == j['proof']['delivered'] and sha(tape[:146*28]) == j['proof']['prefix']
             and digest([j['start'],sha(tape)]) == k, 'not reserved or changed commands')
        tapes.append(tape)
    need(tapes[0][:146*28] == tapes[1][:146*28] and tapes[0] != tapes[1], 'not a common prefix')
    return tapes


def motion(store, box, row, screen, fixed):
    """None = live, Boolean = its unselected sibling. Replay uses the pinned 476 worker."""
    import numpy as np
    import mujoco as mj
    from run213 import engine
    tapes = branch_tapes(store,row)
    live = fixed is None
    need(read(box/'reserved') == row and (live or type(fixed) is bool and
         decision(box,row,read(box/'hand.json')) != fixed), 'attempted second execution of chosen action')
    case = box/('live' if live else 'counter')
    case.mkdir()
    a = row['branches'][0]
    meta, text = task.generate(a['index'],a['role'])
    path = case/'input.bddl'
    put(path,text.encode())
    need(meta['bddl'] == sha(path.read_bytes()) == a['bddl'] and meta['request'] == a['request'], 'task drift')
    world = engine(path,meta['seed'])
    try:
        base.parent.ref.check_spec(meta,world.env.parsed_problem)
        need(not world.env.use_camera_obs and world.env.action_dim == 7, 'wrong action or automatic rendering')
        m,start,_ = control.monitor(world,meta)
        need(canonical(start) == canonical(screen['start']) and digest(start) == a['start'], 'reset drift')
        with mj.Renderer(m.m,height=256,width=256) as renderer:
            camera = rt.Cameras(m,renderer,start)
            log, frames, poses, states, signals = [], [], [], [], []
            contact, applied = sha256(), bytearray()
            camera_ns = 0
            begin = now()

            def capture(t,name):
                nonlocal camera_ns
                need((t,name) == base.VIEWS[len(log)], 'wrong draw')
                ts = now()
                im = camera.capture(name)
                camera_ns += now()-ts
                need(im.shape == (256,256,3) and im.dtype == np.uint8 and im.std() > 1, 'invalid image')
                log.append((t,name))
                if t:
                    frames.append(im.tobytes())

            for view in rt.sim.VIEWS:
                capture(0,view)
            need(canonical(camera.screen) == canonical(screen), 'wrong initial RGB')
            tape = tapes[0][:146*28]  # No suffix until the request has returned.
            for t in range(task.TICKS):
                if t in tool.READ:
                    if t == 146:
                        paused = now()
                    # Exactly the public channel and precision of the paired policy interface.
                    xyz = np.asarray(obs['robot0_eef_pos'])
                    need(xyz.shape == (3,) and xyz.dtype.kind == 'f' and np.isfinite(xyz).all(), 'bad proprioception')
                    poses.append(xyz.astype('<f4').tobytes())
                    capture(t,'agentview')
                if t == 146:
                    capture(t,'robot0_eye_in_hand')
                    raw = b''.join(poses)
                    hand = dict(views=list(map(sha,frames)),um=tool.hand_um(raw), observations=sha(raw),
                                prefix_states=digest(states),prefix_commands=sha(applied))
                    check_hand(hand)
                    need(hand['prefix_commands'] == a['proof']['prefix'] and len(states) == 146, 'early control')
                    if live:
                        choice = ask(store,box,row,hand,frames,raw,begin+task.WALL_NS)
                    else:
                        other, images = handoff(box,row)
                        need(hand == other and frames == images and raw == (box/'eef.bin').read_bytes(),
                             'unmatched physical counterfactual')
                        choice = fixed
                    need(m.state() == states[-1], 'world changed before dispatch')
                    tape = tapes[int(choice)]
                    job = row['branches'][int(choice)]
                    dest = store/job['key']
                    save(dest/'selected',dict(live=live,hand=digest(hand)))
                cmd = np.frombuffer(tape,dtype='<f4',count=7,offset=28*t).copy()
                need(np.isfinite(cmd).all() and np.abs(cmd).max() <= 1, 'invalid actuator')
                if t%20 == 0 or t == 146:
                    need(not stopped(store,box), 'stop requested')
                    control.lift.resources(store)
                stamp = now()
                need(stamp-begin < task.WALL_NS, 'late actuator')
                if t == 146:
                    resume = stamp
                applied.extend(cmd.tobytes())
                obs, _, _, _ = m.env.env.step(cmd)
                need(abs((float(m.d.time)-m.time)*20-(t+1)) < 1e-6, 'physical clock drift')
                states.append(m.state())
                signals.append(m.signals())
                for x in (m.d.xpos[m.ids], m.d.xquat[m.ids], m.d.contact.geom[:m.d.ncon],
                          m.d.contact.pos[:m.d.ncon], m.d.contact.dist[:m.d.ncon]):
                    contact.update(x.nbytes.to_bytes(8,'little'))
                    contact.update(x.tobytes())
            end = now()
            need(bytes(applied) == tape and log == base.VIEWS and end-begin < task.WALL_NS and
                 begin < paused < resume < end, 'dispatch incomplete')
            rec = dict(start=digest(start),key=job['key'],states=digest(states),raw=contact.hexdigest(),
                       signals=signals,commands=sha(applied),sim_us=round((float(m.d.time)-m.time)*1e6))
            put(dest/'input.bddl',path.read_bytes())
            put(dest/'applied.bin',bytes(applied))
            info = dict(motion=rec,wall_ns=end-begin,camera_ns=camera_ns,views=hand['views'],
                        prefix_states=hand['prefix_states'],screen=digest(screen))
            return dict(unit=info,hand=hand,patch=choice,interval=[paused-begin,resume-begin])
    finally:
        world.close()


def paired(row,screen,live,other,turn):
    for m in (live,other):
        need(set(m) == {'unit','hand','patch','interval'} and type(m['patch']) is bool, 'bad branch label')
        j = row['branches'][int(m['patch'])]
        u = m['unit']
        base.check_unit(j,u,screen)
        hand = m['hand']
        check_hand(hand)
        need(hand['views'] == u['views'] and hand['prefix_states'] == u['prefix_states'] and
             hand['prefix_commands'] == j['proof']['prefix'], 'handoff mismatch')
        left,right = m['interval']
        need(type(left) is type(right) is int and 0 < left < right < u['wall_ns'], 'wrong ownership interval')
    before,after = live['interval']
    need(live['patch'] != other['patch'] and live['hand'] == other['hand'] and
         turn['wait_ns'] <= after-before, 'missing sibling or time outside live trial')
    base.pair_check(live['unit'],other['unit'])


def reserve(store, roots, root, row, tapes):
    box = root/row['branches'][0]['proof']['prefix']
    box.mkdir()
    # Reserve BOTH possible actions and resets before entering the live environment.
    for job in row['branches']:
        k,reset,replay = identities(job['key'])
        vacant(roots,[k,reset,replay])
        d = rt.reserve(store,k)
        save(d/'issued.spent',k)
        save(d/'job.json',job)
        put(d/'sent.bin',tapes[k])
        save(rt.reserve(store,reset)/'owner',k)
    save(box/'reserved',row)
    return box


def execute(lane, guard, host, roots, box, row, screen, fixed=None):
    store = roots[0]
    worker = lane.admit('primary')
    guard()
    pid,r = worker.submit(rt.once,host,motion,store,box,row,screen,fixed).result(timeout=230)
    label = 'live' if fixed is None else 'counter'
    j = row['branches'][int(r['patch'])]
    k,_,replay = identities(j['key'])
    folder = store/k
    need((folder/'applied.bin').read_bytes() == (folder/'sent.bin').read_bytes() and
         (r['patch'] == fixed if fixed is not None else r['patch'] == decision(box,row,r['hand'])),
         'incorrect control action')
    save(folder/'measured.json',r)
    save(box/(label+'.returned'),digest(r))
    verifier = lane.admit('verifier')
    guard()
    vacant(roots,[replay])
    save(rt.reserve(store,replay)/'owner',k)
    token = digest(r['unit']['motion'])
    save(folder/'replay.spent',token)
    other,v = verifier.submit(rt.once,host,old.run_one,folder,j,screen,token).result(timeout=230)
    need(pid != other, 'in-process replay')
    save(folder/'pids.json',[pid,other])
    save(folder/'verified.json',v)
    r['unit'].update(v)
    base.check_unit(j,r['unit'],screen)
    return r


def run(admitted, phase, roots, grant, guard):
    """Issue within an already checked, externally supervised, local one-shot process."""
    spec, groups, tapes = admitted
    need(spec == read(plan.HERE/'plan.json') and grant['plan'] == digest(spec) and grant['phase'] == phase and
         grant['worker'] == rt.sim.locked(), 'different release')
    rt.sim.profile()
    guard()
    vacant(roots,plan.keys(spec,phase))
    store = roots[0]
    root = rt.reserve(store,plan.batch(spec,phase))
    save(root/'launch.spent',grant)
    lane = control.Lane(store,root,spec)
    held = []

    def barrier(path,seconds):
        limit = now()+seconds*10**9
        while not path.is_file():
            need(not stopped(store,root) and now() < limit, 'expired inter-process barrier')
            sleep(.05)
        guard()

    try:
        for row in spec['points'][phase]:
            screen = groups[row['branches'][0]['index']]['screens'][0]
            guard()
            box = reserve(store,roots,root,row,tapes)
            measured = execute(lane,guard,spec['host'],roots,box,row,screen)
            barrier(box/'shadow-closed',140)
            held.append((box,row,screen,measured))
            print('live verified',len(held),flush=True)
        barrier(root/'service-exited',100)
        for n,(box,row,screen,measured) in enumerate(held):
            guard()
            other = execute(lane,guard,spec['host'],roots,box,row,screen,not measured['patch'])
            paired(row,screen,measured,other,read(box/'live.json'))
            save(box/'verified',digest([measured,other]))
            print('counter verified',n+1,flush=True)
    finally:
        lane.close()
    table = collect(admitted,phase,store,grant)
    save(root/'closed.json',dict(grant=digest(grant),seal=digest(table)))
    return digest(table)


def collect(admitted,phase,store,grant):
    spec, groups, tapes = admitted
    root = store/plan.batch(spec,phase)
    need(read(root/'launch.spent') == grant and (root/'service-exited').is_file(), 'not closed')
    entries, seen = [], plan.history()
    for row in spec['points'][phase]:
        j = row['branches'][0]
        box = root/j['proof']['prefix']
        group = groups[j['index']]
        hand, frames = handoff(box,row)
        need(read(box/'reserved') == row and (box/'ready').is_file() and (box/'answered').is_file() and
             (box/'shadow-closed').is_file(), 'bad barriers')
        selected = decision(box,row,hand)
        entry = {}
        for which,live in [('live',True),('shadow',False)]:
            job = plan.query(row,hand['views'],hand['um'],live)
            t = read(box/(which+'.json'))
            write = plan.verify_turn(row,hand,live,t,seen)
            need(t['packet'] == sha(plan.peer.wire.packet(job['text'],frames)) and
                 (not live or selected == write), 'wrong answer origin')
            entry[which] = t
        for job, tape in zip(row['branches'],branch_tapes(store,row),strict=True):
            k, _, replay = identities(job['key'])
            d = store/k
            actual = (d/'applied.bin').read_bytes()
            orig = base.skill(store,group['units'][j['role']])
            transmitted, proof = tool.intervene(orig,j['lost'],job['patch'],received=actual)
            live = job['patch'] == selected
            label = 'live' if live else 'counter'
            r = read(d/'measured.json')
            pid1,pid2 = read(d/'pids.json')
            need(d.resolve(strict=True) == d and min(pid1,pid2) > 0 and pid1 != pid2 and
                 proof == job['proof'] and transmitted == tapes[k] == tape and
                 read(store/replay/'owner') == k and read(d/'replay.spent') == digest(r['unit']['motion']) and
                 read(d/'selected') == dict(live=live,hand=digest(hand)) and r['hand'] == hand and
                 read(box/(label+'.returned')) == digest(r) and r['patch'] == job['patch'] and
                 sha((d/'input.bddl').read_bytes()) == j['bddl'] == sha((box/label/'input.bddl').read_bytes()),
                 'incomplete private evidence')
            closing = read(d/'verified.json')
            need(set(closing) == {'replayed','replay_ns'}, 'unexpected replay data')
            r['unit'].update(closing)
            entry[label+'_path'] = r
        a,b = entry['live_path'],entry['counter_path']
        paired(row,group['screens'][0],a,b,entry['live'])
        need(read(box/'verified') == digest([a,b]), 'unclosed pair')
        entries.append(entry)
    return dict(phase=phase,plan=digest(spec),release=digest(grant),entries=entries)
