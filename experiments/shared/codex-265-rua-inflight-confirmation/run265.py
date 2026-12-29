"""CPU-only controlled physical prefixes. Not a task, score or policy run."""
import argparse
from functools import lru_cache
import math
import os
from pathlib import Path
import re
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-264-atlas-tabletop-sorting'))
import gate264 as gate
from gate264 import g, p, need, read, save, encode, sha
import vla_diag_rua_inflight as fx

RESET = '3bfbc038529eadbc324284c0fd2aaba2b729ee0ba8eb31fd58a06498e2db45d0'
POSITIONS = (1,6,12)
CASES = fx.cases(POSITIONS)


@lru_cache(None)
def original():
    doc = read(gate.HERE/'cpu_pilot.json')
    need(sha(encode(doc))==RESET and doc==gate.panel(doc['rows'],True) and doc['passed']==list(range(4)),
         'not the four published starts')
    return doc['rows']


def key(i):
    need(type(i) is int and i in range(4),'not a control surface')
    j = original()[i]['ticket']
    return dict(slot=i,request=j['tasks'][0]['request_id'],reset=original()[i]['branches'][0]['state']['end'])


def plan():
    d = dict(schema=fx.PROFILE,starts=[key(i) for i in range(4)],parent=RESET,commands=sha(fx.commands().tobytes()),
             cases=[list(j) for j in CASES],stack=g.prior()['stack'],assets=p.locked()[0]['assets'])
    return d,sha(encode(d))


@lru_cache(None)
def locked():
    d,pin = plan()
    need(encode(read(HERE/'plan.json'))==encode(d),'changed assignment')
    return pin


def validate_ref(i,ref):
    need(set(ref)=={'states','joints','commands','arm_delta_rad'} and
         ref['states'][0]==key(i)['reset'] and ref['commands']==sha(fx.commands().tobytes()),'native start or actions')
    for field in ('states','joints'):
        values = ref[field]
        need(len(values)==21 and all(re.fullmatch('[a-f0-9]{64}',v) for v in values),'incomplete native trace')
    delta = ref['arm_delta_rad']
    need(len(delta)==20 and all(type(a) is float and math.isfinite(a) and a>=0 for a in delta),'arm displacement')


def prefix(ref,n):
    return dict(states=ref['states'][:n+1],joints=ref['joints'][:n+1],commands=sha(fx.commands()[:n].tobytes()),
                arm_delta_rad=ref['arm_delta_rad'][:n])


def check(doc,pilot):
    need(set(doc)=={'plan','pilot','surfaces'} and doc['plan']==locked() and doc['pilot'] is pilot and
         len(doc['surfaces'])==(1 if pilot else 4),'incomplete registration')
    count = ticks = 0
    for i,group in enumerate(doc['surfaces']):
        need(set(group)=={'key','native','trials'} and group['key']==key(i),'surface identity')
        ref = group['native']
        validate_ref(i,ref)
        for trial,(writer,side,k) in zip(group['trials'],CASES,strict=True):
            n = 20 if side=='outer' else 3+k+int(side=='after')
            part = prefix(ref,n)
            expect = dict(writer=writer,side=side,position=k,host=fx.expected(writer,side,k),
                          witness=dict(ticks=n,commands=part['commands']),prefix=sha(encode(part)))
            need(encode(trial)==encode(expect),'writer, confirmation or motion mismatch')
            count += 1
            ticks += n
    return dict(trials=count,observed_ticks=ticks,native_ticks=len(doc['surfaces'])*20,policy_calls=0)


def setup(path):
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and locked(),'unregistered or visible device')
    path.mkdir()
    need(g.configure(path)==g.prior()['stack'] and p.old.verify_assets()==plan()[0]['assets'],'stack or assets')


def execute(folder,i,case=None):
    s = gate.scene(i)
    folder.mkdir()
    save(folder/'assigned.json',dict(plan=locked(),key=key(i),case=case))
    path,seed = g.admission.task_file(s,0,'ap-br',folder)
    env = g.engine(path,seed)
    try:
        reset = gate.observe(env,s)
        need(encode(reset)==encode(original()[i]['branches'][0]),'different physical handover')
        e = env.env
        arm = np.asarray(e.robots[0]._ref_joint_pos_indexes,dtype=int)
        need(arm.shape==(7,) and len(set(arm))==7,'seven arm joints')
        states,joints,sent = [],[],[]

        def observe():
            data = env.sim.data._data
            state = np.asarray(env.get_sim_state(),dtype='<f8')
            q = np.asarray(data.qpos[arm],dtype='<f8').copy()
            need(not data.warning.number.any() and np.isfinite(state).all() and np.isfinite(q).all(),'bad physics')
            return sha(state.tobytes()),q

        def record():
            state,q = observe()
            states.append(state)
            joints.append(q)

        def step(u):
            need(u.dtype==np.float32 and u.shape==(7,),'action shape')
            sent.append(u.astype('<f4',copy=True).tobytes())
            obs,_,_,_ = e.step(u.copy())
            record()
            return obs

        record()
        need(states[0]==key(i)['reset'],'start changed')
        if case is None:
            response = None
            for row in fx.commands():
                step(row)
        else:
            response = fx.exercise(*case,e._get_observations(),step)
        actual,q = observe()
        need(actual==states[-1] and q.tobytes()==joints[-1].tobytes() and len(sent)+1==len(states)
             and b''.join(sent)==fx.commands()[:len(sent)].tobytes(),'unexpected additional step')
        trace = dict(states=states,joints=[sha(t.tobytes()) for t in joints],commands=sha(b''.join(sent)),
                     arm_delta_rad=np.max(np.abs(np.diff(joints,axis=0)),axis=1).tolist())
        save(folder/'trace.json',trace)
        return trace,response
    finally:
        env.close()


def surface(root,i):
    folder = root/str(i)
    folder.mkdir()
    native = folder/'native'
    subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'native',str(native),'--slot',str(i)],
                   check=True,timeout=150)
    ref = read(native/'reference/trace.json')
    validate_ref(i,ref)
    rows = []
    for index,case in enumerate(CASES):
        dst = folder/f'case-{index:02}'
        trace,result = execute(dst,i,case)
        need(encode(trace)==encode(prefix(ref,result['witness']['ticks'])),'command or state disagreement')
        trial = dict(writer=case[0],side=case[1],position=case[2],prefix=sha(encode(trace)),**result)
        save(dst/'verified.json',trial)
        rows.append(trial)
        print(i,index,*case,result['witness']['ticks'],flush=True)
    return dict(key=key(i),native=ref,trials=rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('phase',choices=('pilot','remaining','native'))
    ap.add_argument('folder',type=Path)
    ap.add_argument('--pilot-pin')
    ap.add_argument('--slot',type=int,choices=range(4))
    arg = ap.parse_args()
    root = arg.folder.resolve()
    need((arg.slot is not None)==(arg.phase=='native') and (arg.pilot_pin is not None)==(arg.phase=='remaining'),
         'incompatible arguments')
    if arg.phase=='native':
        setup(root)
        execute(root/'reference',arg.slot)
        return
    pilot = arg.phase=='pilot'
    if pilot:
        setup(root)
        groups = []
    else:
        first = read(root/'pilot.json')
        check(first,True)
        need(sha(encode(first))==arg.pilot_pin,'pilot mismatch')
        setup(root/'remaining')
        groups = first['surfaces']
    for i in ([0] if pilot else [1,2,3]):
        groups.append(surface(root,i))
    doc = dict(plan=locked(),pilot=pilot,surfaces=groups)
    summary = check(doc,pilot)
    save(root/('pilot.json' if pilot else 'complete.json'),doc)
    print('SEALED',sha(encode(doc)),summary,flush=True)


if __name__=='__main__':
    main()
