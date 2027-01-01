"""Local trusted lift runtime. One controller per pipe, one spent physical key per request."""
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
import multiprocessing as mp
import os
from time import perf_counter_ns as now

import vla_diag_rua_mixed_lift as host
import vla_diag_rua_lift_runtime as base
from vla_diag_rua_lift_runtime import rt, physical
from vla_diag_rua_mixed_lift import N, STRIDE, need, canonical, digest, pairs, read, save, sha, task


def preflight(cat, plan, pin, store, upper, skill, asset=None):
    host.check_plan(cat, plan, pin)
    base.files_ok(plan,upper,skill,asset)
    root = store.resolve(strict=True)
    need(root.is_dir() and not root.is_relative_to(host.lift.ref.ROOT), 'private permanent store required')
    physical.resources(root)
    names = ['batch-'+pin]
    for job in plan['jobs']:
        keys = host.aliases(plan['actor'],job)
        need(keys[0] == job['key'], 'wrong canonical key')
        names.extend(keys)
    need(len(names) == len(set(names)) and not any((root/k).exists() or (root/k).is_symlink() for k in names),
         'already reserved, attempted or uncertain; do not retry')
    print('unissued',len(plan['jobs']),pin,flush=True)
    return root


def control(initial, cap, cameras, text, actor, upper, skill):
    from vla_diag_rua_native_window import validate, Frames, INPUTS, VIEWS, CommandWindow, observe
    raw = initial
    frames = Frames(cameras.capture, lambda t,c,p,image:image, version=host.VERSION, permissions={'rgb':VIEWS})
    blocks, proposals = [], []

    def advance(cmd):
        nonlocal raw
        raw = cap.step(cmd.copy())
        return raw

    def packet(t):
        fields = {k:raw[k] for k in INPUTS[2:]}
        for key,name in zip(INPUTS[:2], VIEWS, strict=True):
            fields[key] = window.read(name,frame=t,profile='rgb')
        return rt.wire(observe(text,fields))

    timestamps = []
    def timer():
        t = now()
        if not timestamps:
            timestamps.append(t)
        return t

    window = CommandWindow(text,initial,advance,budget=N,wall_ns=task.WALL_NS,frames=frames,clock=timer)
    start, = timestamps
    cut = start+task.WALL_NS
    while window.tick < N:
        t = window.tick
        one = packet(t)
        proposal, upper_ns = upper(one,cut)
        other, skill_ns, writer, width = None, 0, 'direct', actor['direct']
        if proposal is None:
            need(skill is not None and actor['skill'] is not None, 'unregistered skill')
            other = packet(t)
            need(other == one, 'skill received a different observation')
            proposal, skill_ns = skill(other,cut)
            writer, width = 'skill', actor['motor']
        full = validate(proposal,width)
        used = min(width,N-t)
        need(now() < cut, 'proposal arrived after deadline')
        ticket = window.issue(writer,used,frame=t)
        status = window.submit(ticket,proposal[:used].tolist())
        need(status == window.status(ticket) and status['status']=='completed' and not status['wall_reached'] and
             status['executed'] == status['acknowledged'] == used and window.tick == t+used == len(cap.actions),
             'uncertain physical delivery')
        sent = b''.join(cap.actions[t:t+used])
        need(sent == full[:28*used], 'changed command')
        proposals.append(full)
        blocks.append(dict(at=t, used=used, writer=writer, packet=sha(one), skill_packet=sha(other) if other else None,
                           upper_ns=upper_ns,skill_ns=skill_ns, proposal=sha(full), selected=sha(full[:28*used]),
                           **host.segment(sent)))
    wall = now()-start
    need(0 < wall < task.WALL_NS, 'wall budget exhausted')
    cam = dict(requests=frames.requests,captures=frames.captures,hits=frames.hits,ns=frames.wait_ns)
    return wall, dict(blocks=blocks,camera=cam,grants=window.grants), b''.join(proposals)


def measure(folder, s, job, actor, upper, skill):
    import mujoco as mj
    with base.scene(folder,s,job,False) as (m,start,obs,text), ExitStack() as stack:
        cap = base.Capture(m,STRIDE)
        renderer = stack.enter_context(mj.Renderer(m.m,height=256,width=256))
        cams = base.Witness(rt.Cameras(m,renderer,start),job,s['screen'])
        up = stack.enter_context(rt.peer(upper,actor['upper'],actor['direct']))
        low = stack.enter_context(rt.peer(skill,actor['skill'],actor['motor'])) if skill else None
        try:
            wall,trace,proposals = control(obs,cap,cams,text,actor,up,low)
        finally:
            if cams.receipt is not None:
                save(folder/'first.json',cams.receipt)
        elapsed = round((float(m.d.time)-m.time)*1e6)
    physical.put(folder/'native.bin',proposals)
    physical.put(folder/'applied.bin',b''.join(cap.actions))
    trace.update(screen=digest(cams.screen),**cap.result())
    wait = sum(b['upper_ns']+b['skill_ns'] for b in trace['blocks'])
    row = pairs.record(job,screen=cams.screen,signals=cap.signals,sim_us=elapsed,wall_ns=wall,wait_ns=wait)
    host.rhythm(actor,trace,row)
    return dict(record=row,trace=trace,slices=cap.blocks,first=cams.receipt)


def check_tapes(actor, blocks, native, applied):
    """Second process: independently cut the two private byte strings and compare every prefix."""
    import struct
    k = t = 0
    for b in blocks:
        h = actor['direct' if b['writer']=='direct' else 'motor']
        used = min(h,N-t)
        full = native[k:k+h*28]
        sent = applied[t*28:(t+used)*28]
        need(used > 0 and b['at'] == t and b['used'] == used and len(full) == h*28 and
             all(-1 <= v <= 1 for v in struct.unpack('<%df'%(7*h),full)) and full[:used*28] == sent and
             b['proposal'] == sha(full) and b['selected'] == sha(sent) and
             all(b[key] == value for key,value in host.segment(sent).items()), 'changed proposal, tail or actuator')
        k += h*28
        t += used
    need(t == N and k == len(native) and len(applied) == t*28, 'trailing or incomplete tape')


def token(s, unit):
    motion = digest(host.motion(s,unit))
    return dict(commands=unit['trace']['commands'],attested=digest([motion,unit['slices']]),mixed=host.proof(s,unit))


def replay(folder, s, job, actor, permit):
    unit = read(folder/'measured.json')
    need(read(folder/'replay.spent') == permit == token(s,unit), 'unbound replay')
    host.rhythm(actor,unit['trace'],unit['record'])
    check_tapes(actor,unit['trace']['blocks'],(folder/'native.bin').read_bytes(),(folder/'applied.bin').read_bytes())
    result = base.replay(folder,s,job,STRIDE,permit)
    need(result['attested'] == permit['attested'], 'independent physics mismatch')
    return dict(result,attested=permit['mixed'])


def invoke(pin, fn, *args):
    need(host.host_pin() == pin, 'mixed worker source changed')
    return base.invoke(host.lift.host_pin(),fn,*args)


def dispatch(cat, plan, pin, store, upper, skill, asset=None):
    root = preflight(cat,plan,pin,store,upper,skill,asset)
    for k,v in rt.sim.platform.environment(root).items():
        if os.environ.get(k) != v:
            os.environ[k] = v
    for k in ('MUJOCO_EGL_DEVICE_ID','PYOPENGL_PLATFORM','ATLAS_POLICY_DEVICE'):
        os.environ.pop(k,None)
    rt.sim.profile()
    starts = {s['id']:s for s in cat['starts']}
    actor = plan['actor']
    batch = rt.reserve(root,'batch-'+pin)
    save(batch/'plan.json',plan)
    folders = [rt.reserve(root,j['key']) for j in plan['jobs']]
    ev = dict(plan=pin,units=[])

    def guard():
        physical.resources(root)
        base.files_ok(plan,upper,skill,asset)
        need(not (batch/'STOP').exists() and host.host_pin() == plan['host'], 'stop or source drift')

    opts = dict(max_workers=1,mp_context=mp.get_context('spawn'),initializer=rt.sim.initialize,
                initargs=(batch,rt.sim.locked()))
    with ProcessPoolExecutor(**opts) as primary, ProcessPoolExecutor(**opts) as secondary:
        for folder,job in zip(folders,plan['jobs'],strict=True):
            s = starts[job['quartet']]
            args = folder,s,job,actor
            guard()
            save(folder/'issued.spent',job['key'])
            print('issued',job['quartet'],job['role'],flush=True)
            one,u = primary.submit(invoke,plan['host'],measure,*args,upper,skill).result(timeout=480)
            save(folder/'measured.json',u)
            guard()
            permit = token(s,u)
            save(folder/'replay.spent',permit)
            two,back = secondary.submit(invoke,plan['host'],replay,*args,permit).result(timeout=240)
            need(one != two, 'same replay process')
            u['attested'] = back.pop('attested')
            u['trace'].update(back)
            host.audit(s,actor,job,u)
            save(folder/'verified.json',u)
            ev['units'].append(u)
            print('verified',job['quartet'],job['role'],flush=True)
    seal = digest(ev)
    result = host.verify(cat,plan,pin,ev,seal)
    save(batch/'evidence.json',ev)
    save(batch/'report.json',result)
    print('closed',pin,seal,flush=True)
