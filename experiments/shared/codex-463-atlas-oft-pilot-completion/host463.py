"""Physical endpoint for the five remaining OFT pilot pairs, never a launch permission.

Both the camera path and each offline replay use the 410-kit slot, not the offset
in a pilot, the order in a batch, or the number of packets already observed.
"""
import gc
import io
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-459-atlas-oft-native-pairs')]
from host459 import (H, N, PLAN, Transport, camera, check_handshake, handover, np, panel,
                     pin, read, relay, replay_check, require, reset, save, sealed, sha,
                     sim, trial_for, witness)

SLOTS = (84,85,174,175,260,261,330,331,334,335)
REPLIES = 1 + len(SLOTS)*(1 + N//H)
CLAIMS = 2 + len(SLOTS)*(3 + N//H)


def match(a,b):
    x,y = a['task'],b['task']
    require(a['layer']==b['layer'] and a['objects']==b['objects'] and
            all(x[k]==y[k] for k in ('start_id','scene_id','seed','physical_sha256','init')) and
            all(a['expected'][k]==b['expected'][k] for k in ('trace','end','seed','rgb')) and
            (x['goal'],y['goal'])==('ap-br','ar-bp') and x['instruction']!=y['instruction'],
            'not an opposite-instruction pair')


def roster(kit):
    require(kit.is_absolute() and kit.resolve(strict=True)==kit, 'indirect kit')
    plan = panel.verified(panel.HERE/'plan.json', PLAN)
    records = panel.receipts.kit_records(kit, panel.KIT)
    require(list(records)==[t['request'] for t in plan['jobs']] and
            tuple(plan['pilot_slots'])==(0,1,*SLOTS)==panel.SLOTS, 'wrong kit or order')
    batch = []
    for slot in SLOTS:
        t = plan['jobs'][slot]
        record = records[t['request']]
        require(t['slot']==slot and pin(record)==plan['records'][slot], 'wrong global ticket')
        trial = trial_for(record, t, plan['actor'])
        meta, text = trial.scene.compile(trial.init, trial.goal)
        require(pin(meta)==pin(record['task']) and list(trial.scene.objects)==record['objects'] and
                sha(text.encode())==record['expected']['bddl'], 'recompiled task mismatch')
        if slot%2:
            match(batch[-1][1], record)
        batch.append((t, record, trial))
    require(len({r['task']['start_id'] for _,r,_ in batch})==5,'duplicate start')
    return plan, batch


def for_replay(kit, slot):
    require(type(slot) is int and slot in SLOTS, 'unissued replay slot')
    _, batch = roster(kit)
    row, = [item for item in batch if item[0]['slot']==slot]
    return row


def replay(kit, root, index):
    require(type(index) is int and index in SLOTS and root.is_absolute() and root.resolve(strict=True)==root
            and os.environ.get('CUDA_VISIBLE_DEVICES')=='' and not any(k.startswith('ATLAS_') for k in os.environ)
            and not {'MUJOCO_EGL_DEVICE_ID','MUJOCO_GL','PYOPENGL_PLATFORM'} & os.environ.keys()
            and not {'torch','jax','libero','mujoco','robosuite'} & sys.modules.keys(), 'not a fresh CPU process')
    ticket, record, trial = for_replay(kit,index)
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


def serve(kit, root, egl, hello, grant, exchange, accept):
    """Only from an externally authorized, exclusive and deadline-bounded launcher.

    grant(stage,ticket,proof) must spend each physical or replay key globally before returning
    True. exchange(key,packet) goes through Relay with its own one-way durable journal. accept
    must check the complete receipt and the separately logged relay data before allowing the next trial.
    """
    plan, batch = roster(kit)
    check_handshake(hello,plan['actor'])
    require(type(egl) is int and egl>=0 and os.environ.get('MUJOCO_EGL_DEVICE_ID')==str(egl)
            and root.is_absolute() and root.resolve()==root and not os.path.lexists(root), 'invalid workspace or EGL')
    root.mkdir(mode=0o700)
    require(reset.configure(root)==camera.cpu.STACK, 'renderer stack drift')
    spent, rows = set(), []
    for ticket, record, trial in batch:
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
    require(len(spent)==REPLIES-1, 'incomplete batch')
    save(root/'batch.json',rows)
    return pin(rows)


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='inspect':
        model, registered = roster(Path(sys.argv[2]).resolve(strict=True))
        print(pin([t for t, _, _ in registered]))
    else:
        require(len(sys.argv)==5 and sys.argv[1]=='replay' and sys.argv[4] in tuple(map(str,SLOTS)), 'bad private child invocation')
        replay(Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4]))
