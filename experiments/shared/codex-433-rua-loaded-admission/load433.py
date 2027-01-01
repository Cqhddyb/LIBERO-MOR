"""Two synthetic loaded control runs. Never dispatches an evaluation request."""
import argparse
from contextlib import ExitStack
import os
from pathlib import Path
import struct
import sys
from time import sleep, perf_counter_ns as clock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/'codex-430-rua-physical-clock'), str(HERE.parents[2]/'scripts')]
import fixture430 as fixture
import vla_diag_rua_host_jitter as timing
import vla_diag_rua_timed_receiver as receiver
from vla_diag_pair_host import canonical, digest, need, read, save, sha, source

PAD = 30_000_000
DEMO = '40154f2453b6e083bc07d89917b0fc02e3c60adafa388bef5cf1eb0fdf63f584'


def identity():
    files = [Path(x.__file__) for x in (fixture,timing,receiver)] + [Path(__file__)]
    files.extend(fixture.HERE/(name+'.py') for name in ('upper','skill'))
    files.extend(HERE.parents[2]/'scripts'/('vla_diag_rua_'+k+'.py') for k in ('physical_clock','tick_audit'))
    return dict(schema='artificial-loaded-clock-v1',fixture=DEMO,load_ns=PAD,policy_score=None,task_count=0,
                code={f.name:source(f) for f in files})


def verify(doc):
    original = read(fixture.HERE/'slider.json')
    need(digest(original)==DEMO and canonical(doc['identity'])==canonical(identity()) and
         [d['mode'] for d in doc['arms']]==['A','B'],'changed fixture, source, order or setting')
    result = {}
    for d in doc['arms']:
        need(type(d['setup_ns']) is int and d['setup_ns']>0,'missing bootstrap clock')
        if 'miss' in d:
            need(set(d)=={'mode','setup_ns','miss'}, 'score on a failed host')
            r = d['miss']
            item = receiver.validate_miss(r)
            need(item['service_ns'] is None or item['service_ns']>=PAD,'short service')
            a,b = r['prior_writes'],r['prior_confirmed']
        else:
            t = d['trace']
            need(t['screen']==digest(original['screen']),'unmatched initial screen')
            item = fixture.check(dict(original,trace=t,setup_ns=d['setup_ns'],summary=d['summary']))
            item = dict(qualified=True,**item)
            a,b = t['writes_ns'],t['confirmed_ns']
        need(all(y-x>=PAD for x,y in zip(a,b,strict=True)), 'load below minimum')
        item['prefix_lag'] = timing.distribution([v-i*fixture.STEP for i,v in enumerate(a,1)]) if a else None
        result[d['mode']] = item
    return result


def one(mode,expected):
    import numpy as np
    import mujoco as mj
    from vla_diag_rua_physical_clock import Views
    from vla_diag_pair_runtime import peer

    class Slow(Views):
        def read(self,frame):
            if frame==0:
                sleep(.125)
            return super().read(frame)

    t0 = clock()
    model = mj.MjModel.from_xml_string(fixture.XML)
    data = mj.MjData(model)
    mj.mj_forward(model,data)
    positions = []

    def obs():
        positions.append(float(data.qpos[0]))
        return dict(robot0_eef_pos=np.array([data.qpos[0],0.,1.]),robot0_eef_quat=np.array([0.,0.,0.,1.]),
                    robot0_gripper_qpos=np.zeros(2))

    def step(cmd):
        due = clock()+PAD
        data.ctrl[0] = cmd[0]
        mj.mj_step(model,data,nstep=25)
        need(abs(data.time*20-len(positions))<1e-6,'wrong slider clock')
        load.until(due)
        return obs()

    with ExitStack() as stack:
        views = Slow(stack,model,[0,1],dict(end=sha(data.qpos.tobytes())),expected)
        workers = [stack.enter_context(peer(f,source(f),20)) for f in (fixture.HERE/'upper.py',fixture.HERE/'skill.py')]
        stack.enter_context(timing.resolution())
        load = stack.enter_context(timing.Timer())
        waiter = receiver.Plain() if mode=='A' else stack.enter_context(timing.Timer())
        setup = clock()-t0
        try:
            trace,tape,proposals,packets = receiver.run(waiter,views,data,obs(),'Synthetic slider only.',step,*workers)
        except receiver.Miss as miss:
            return dict(mode=mode,setup_ns=setup,miss=miss.receipt)
    need(len(positions)==281,'missing physical tick')
    for r,packet in zip(trace['rows'],packets,strict=True):
        state = struct.pack('<9f',positions[r['frame']],0,1,0,0,0,1,0,0)
        need(packet[-36:]==state and sha(packet)==r['packet'] and packet[4:].startswith(b'Synthetic slider only.'),
             'state or instruction drift')
    summary = receiver.audit(trace,20,True,tape=tape,proposals=proposals)
    return dict(mode=mode,setup_ns=setup,trace=trace,summary=summary)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--new',type=Path)
    mode.add_argument('--verify',nargs=2,metavar=('FILE','PIN'))
    args = parser.parse_args()
    if args.new:
        need(sys.version.split()[0]=='3.10.22' and sys.platform=='win32' and sys.flags.isolated and
             sys.flags.dont_write_bytecode and not args.new.exists(),'new file and registered runtime required')
        os.environ.update(CUDA_VISIBLE_DEVICES='',MUJOCO_GL='glfw',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
        original = read(fixture.HERE/'slider.json')
        need(digest(original)==DEMO,'wrong geometry')
        doc = dict(identity=identity(),arms=[])
        for flag in 'AB':
            part = one(flag,original['screen'])
            doc['arms'].append(part)
            print(flag,'overrun' if 'miss' in part else 'complete',flush=True)
        save(args.new,doc)
    else:
        doc = read(Path(args.verify[0]))
        need(digest(doc)==args.verify[1],'wrong seal')
    print(canonical(verify(doc)))
    print('SHA-256',digest(doc))
