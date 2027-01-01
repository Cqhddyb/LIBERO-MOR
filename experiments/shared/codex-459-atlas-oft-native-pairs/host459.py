"""Physical half of the first native OFT pair. No service, scheduler or authority by itself.

An evaluator provides a fresh directory on the verified host, the exclusive EGL context,
a deadline, and the three callbacks below. Only the trusted relay sees control messages;
the policy must only see the native reset and prediction packets. No warm-up queries.
"""
import gc
import io
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import relay459 as relay
from transport459 import H, N, PLAN, Transport, check_handshake, np, panel, pin, require, sha

# Reuse the camera/physics routines, NOT the pi05 bootstrap, warm-up or session protocol.
sys.path.insert(0, str(panel.S/'codex-302-atlas-pi05-chunk'))
from host302 import camera, reset, handover, trial_for, sim, clock_report, breadth, components


def read(path):
    require(path.resolve(strict=True)==path and path.is_file(), 'indirect or absent file')
    return panel.load(path.read_bytes())


def save(path, obj):
    raw = json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    relay.store(path, raw+b'\n')


def roster(kit):
    require(kit.is_absolute() and kit.resolve(strict=True)==kit, 'indirect kit')
    plan = panel.verified(HERE/'plan.json', PLAN)
    records = panel.receipts.kit_records(kit, panel.KIT)
    require(list(records)==[t['request'] for t in plan['jobs']] and plan['pilot_slots'][:2]==[0,1],
            'wrong kit or order')
    pair = []
    for t in plan['jobs'][:2]:
        record = records[t['request']]
        require(pin(record)==plan['records'][t['slot']], 'wrong pair')
        trial = trial_for(record, t, plan['actor'])
        meta, text = trial.scene.compile(trial.init, trial.goal)
        require(pin(meta)==pin(record['task']) and list(trial.scene.objects)==record['objects'] and
                sha(text.encode())==record['expected']['bddl'], 'recompiled task mismatch')
        pair.append((t, record, trial))
    return plan, pair


def witness(ticket, parent, pid, model):
    require(type(pid) is int and type(parent) is int and pid>0 and parent>0 and pid!=parent,
            'not a separate replay process')
    return dict(key=ticket['key'], primary_pid=parent, replay_pid=pid, digest=pin(model))


def replay_check(primary, tape, replayed):
    cmds, physics, detail, online = replayed
    require(online is None and type(cmds) is type(tape) is np.ndarray and cmds.shape==tape.shape==(N,7)
            and cmds.dtype==tape.dtype==np.dtype('<f4') and cmds.tobytes()==tape.tobytes()
            and sha(tape.tobytes())==physics['commands_sha256'] and pin(physics)==pin(primary['physical'])
            and len(detail['states'])==N, 'command or physics disagreement')
    private = dict(primary['private'])
    clock = private.pop('clock')
    first = physics['process']['terminal']['strict_first']
    times = clock_report(clock, N, first)
    require(pin(private)==pin(detail) and times is not None and pin(times)==pin(primary['online']['clock']),
            'state sequence or timing disagreement')
    return physics


def replay(kit, root, index):
    require(type(index) is int and index in (0,1) and root.is_absolute() and root.resolve(strict=True)==root
            and os.environ.get('CUDA_VISIBLE_DEVICES')=='' and not any(k.startswith('ATLAS_') for k in os.environ)
            and not {'MUJOCO_EGL_DEVICE_ID','MUJOCO_GL','PYOPENGL_PLATFORM'} & os.environ.keys()
            and not {'torch','jax','libero','mujoco','robosuite'} & sys.modules.keys(), 'not a fresh CPU process')
    plan, pair = roster(kit)
    ticket, record, trial = pair[index]
    path = root/ticket['key']
    lock = read(path/'replay.spent')
    require(lock==dict(ticket=ticket, parent=os.getppid(), plan=PLAN) and
            read(path/'attempt')==ticket and not (root/'STOP').exists(), 'invalid replay grant')
    save(path/'child.spent', dict(pid=os.getpid()))
    require(reset.configure(path)==camera.cpu.STACK, 'replay stack drift')
    tape = np.load(path/'actions.npy', allow_pickle=False)
    env, _ = handover(kit, record, trial, index, None)
    try:
        outcome = sim.episode(env, trial, N, replay=tape)
    finally:
        env.close()
    # Do not use the primary outcomes or clock as inputs to the simulator.
    physics = replay_check(read(path/'primary.json'), tape, outcome)
    save(path/'replay.json', witness(ticket, lock['parent'], os.getpid(), physics))


def separate(kit, root, ticket, physics):
    path = root/ticket['key']
    save(path/'replay.spent', dict(ticket=ticket, parent=os.getpid(), plan=PLAN))
    clean = {k:v for k,v in os.environ.items() if not k.startswith('ATLAS_') and
             k not in ('MUJOCO_GL','PYOPENGL_PLATFORM','MUJOCO_EGL_DEVICE_ID')}
    clean['CUDA_VISIBLE_DEVICES'] = ''
    args = [sys.executable,'-B','-S',str(Path(__file__).resolve()),'replay',str(kit),str(root),str(ticket['slot'])]
    with subprocess.Popen(args, env=clean, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL) as p:
        try:
            require(p.wait(timeout=240)==0, 'CPU replay failed')
        finally:
            if p.poll() is None:
                p.kill()
        expected = witness(ticket,os.getpid(),p.pid,physics)
    require(read(path/'child.spent')==dict(pid=p.pid) and read(path/'replay.json')==expected,
            'not the expected independent replay')
    return expected['digest']


def sealed(plan, ticket, record, trial, actual, transport, physics, online, replayed):
    times = dict(online)
    ms = times.pop('worker_ms')
    require(len(ms)==N//H and np.isfinite(ms).all() and min(ms)>0, 'missing worker timing')
    times['worker_ms_p50_p95'] = np.percentile(ms,[50,95]).tolist()
    out = dict(key=ticket['key'], goal=trial.goal, condition='clean', effect=None,
               physical=physics, online=times, replay=replayed)
    receipt = dict(ticket=ticket, actual=actual, transport=transport, result=out)
    flags = breadth.checked_trial(trial,out,N,plan['actor'])
    components.validate_events(trial,N,out,H,flags)
    panel.receipts.check(record,receipt,ticket,H)
    return receipt


def serve(kit, root, egl, hello, grant, exchange, accept):
    """Only from an externally authorized, exclusive and deadline-bounded launcher.

    grant(stage,ticket,proof) must spend each physical or replay key globally before returning
    True. exchange(key,packet) goes through Relay with its own one-way durable journal. accept
    must check the complete receipt and the separately logged relay data before allowing slot 1.
    """
    plan, pair = roster(kit)
    check_handshake(hello,plan['actor'])
    require(type(egl) is int and egl>=0 and os.environ.get('MUJOCO_EGL_DEVICE_ID')==str(egl)
            and root.is_absolute() and root.resolve()==root and not os.path.lexists(root), 'invalid workspace or EGL')
    root.mkdir(mode=0o700)
    require(reset.configure(root)==camera.cpu.STACK, 'renderer stack drift')
    spent, rows = set(), []
    for ticket, record, trial in pair:
        require(not (root/'STOP').exists() and grant('physical',ticket,None) is True, 'no physical authority')
        path = root/ticket['key']
        path.mkdir(mode=0o700)
        save(path/'attempt',ticket)
        env, actual = handover(kit,record,trial,ticket['slot'],egl)
        try:
            tool = Transport(plan,ticket['slot'],record,actual,hello,spent,exchange)
            require(grant('admitted',ticket,actual) is True, 'handover not acknowledged')
            tape, physics, detail, online = sim.episode(env,trial,N,client=tool)
            proof = tool.finish(tape)
        finally:
            env.close()
        buf = io.BytesIO()
        np.save(buf,tape,allow_pickle=False)
        relay.store(path/'actions.npy',buf.getvalue())
        save(path/'primary.json',dict(physical=physics,private=detail,online=online))
        require(not (root/'STOP').exists() and grant('replay',ticket,proof) is True, 'no replay authority')
        replayed = separate(kit,root,ticket,physics)
        receipt = sealed(plan,ticket,record,trial,actual,proof,physics,online,replayed)
        save(path/'receipt.json',receipt)
        require(accept(receipt) is True, 'not accepted by the coordinator')
        rows.append(receipt)
        gc.collect()
    require(len(spent)==2*(1+N//H), 'incomplete pair')
    save(root/'pair.json',rows)
    return pin(rows)


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='inspect':
        model, registered = roster(Path(sys.argv[2]).resolve(strict=True))
        print(pin([t for t, _, _ in registered]))
    else:
        require(len(sys.argv)==5 and sys.argv[1]=='replay' and sys.argv[4] in ('0','1'), 'bad private child invocation')
        replay(Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4]))
