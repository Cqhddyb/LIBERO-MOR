"""Actual continuous physics, freshly rendered returns and a deterministic non-model fixture."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import gc
import multiprocessing
import os
from pathlib import Path
import sys
import traceback
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read321 as audit
from read321 import old,h,api,bridge,read,pin,need,plan,panel,PILOT
import run319 as source_gate
from run319 import camera, control, save, sha, roster
import physical300 as physical
from capture305 import FreshPair

PLAN = '8b319b452e4395334f2edcf60abde21030bf9a711654a1d93279fca33eb183dc'


def preflight():
    source_gate.preflight()
    need(pin(plan())==PLAN and physical.r is source_gate.crossed and api is physical.api and
         physical.r.WAIT.tobytes()==h.IDLE and not {'torch','libero','mujoco'} & sys.modules.keys(),
         'runtime changed')
    for q in panel():
        s = control.cpu.scene(q['slot'])
        need(s.detail(q['goal'])['instruction']==h.instruction(q['objects'],q['goal']),'wrong user request')
    print('LIVE',pin(panel()),PLAN,flush=True)


def inputs(source,i):
    need(type(i) is int and i in plan()['ids'],'unregistered synthetic request')
    q = panel()[i]
    t = roster('pilot',PILOT)[4*(i//2)]
    j,src,_,prefix,trace = source_gate.evidence(source,t)
    need(j['goal']==q['initial'] and j['slot']==q['slot'] and j['reset']==q['reset'] and
         sha(prefix.tobytes())==q['prefix'],'wrong source')
    return q,t,j,src,prefix,trace


def fixture(i,events):
    schedule = audit.answers(i)
    def inner(line):
        text,_,images = bridge.packet.unpack(line)
        need(schedule,'extra inner question')
        return bridge.reply(bridge.packet.key(text,images),schedule.pop(0))
    def answer(line):
        response,event = bridge.bridge(line,inner,'composed','direct')
        events.append(event)
        return response
    return answer


def live(sim,q,folder,before):
    import mujoco as mj
    env = sim.env
    def factory():
        model = env.sim.model._model
        model.vis.quality.offsamples = 0
        return mj.Renderer(model,height=256,width=256)
    def render(renderer):
        arrays = physical.r.frames.images(env,renderer)
        stamps = physical.r.frames.colors(arrays)
        if len(sim.actions)==280:
            need(sim.states[-1]==q['handback'] and stamps==q['rgb'],'hand-back image drift')
        return tuple(arrays[c+'_color'].tobytes() for c in camera.sensor.CAMERAS)
    events = []
    with FreshPair(sim,factory,render) as sensor:
        sim.capture = sensor.capture
        reset = h.clock()-before
        receipt = api.run(folder,sim.registration,sim,fixture(q['index'],events))
    elapsed = h.clock()-before
    tape,proof = sim.finish(receipt)
    row = dict(index=q['index'],registration=sim.registration,receipt=receipt,reset_ns=reset,elapsed_ns=elapsed,
               physical=pin(proof),camera=sensor.evidence(),events=events)
    with (folder/'actions.npy').open('xb') as out:
        np.save(out,tape,allow_pickle=False)
    save(folder/'proof.json',proof)
    save(folder/'primary.json',row)
    return proof


def execute(args):
    root,source,i,replay = args
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and 'torch' not in sys.modules and
         os.environ.get('LIBERO_CONFIG_PATH')==str(root/'config') and not (root.parent/'STOP').exists(),
         'unsafe environment or stopped')
    q,t,j,src,prefix,trace = inputs(source,i)
    folder = root/str(i)
    token = dict(plan=PLAN,question=pin(q))
    if replay:
        need(read(folder/'start.json')==token,'wrong session')
        save(folder/'replay.lock',token)
    else:
        folder.mkdir()
        save(folder/'start.json',token)
    env = None
    try:
        before = h.clock()
        env,s = control.handover(j,src,True)
        if not replay:
            sim = physical.Sim(env,s,prefix,q,old.CONTROL)
            proof = live(sim,q,folder,before)
            need(proof['states'][0]==trace,'prefix trace drift')
            return i
        row = read(folder/'primary.json')
        proof = read(folder/'proof.json')
        tape = np.load(folder/'actions.npy',allow_pickle=False)
        need(pin(proof)==row['physical'] and proof['states'][0]==trace,'wrong proof')
        row['replay'] = physical.replay(env,s,t,prefix,tape,row['registration'],row['receipt'],proof)
        audit.verify(q,row)
        save(folder/'verified.json',row)
        return row
    except BaseException:
        with (folder/'error.txt').open('x',encoding='utf8') as out:
            out.write(traceback.format_exc())
        raise
    finally:
        if env is not None:
            env.close()
        del env
        gc.collect()


def collect(root,source):
    need(pin(read(root/'grant.json'))==PLAN==pin(read(root.parent/'fixture.permit')),'different permit')
    rows = read(root/'records.json')
    audit.verify_all(rows)
    for i,row in enumerate(rows):
        q,_,_,_,prefix,trace = inputs(source,i)
        folder = root/str(i)
        d = row['receipt']
        private = folder/d['session']
        proof = read(folder/'proof.json')
        tape = np.load(folder/'actions.npy',allow_pickle=False)
        need(folder.resolve(strict=True)==folder and not (folder/'error.txt').exists() and
             pin(row)==pin(read(folder/'verified.json'))==pin(dict(read(folder/'primary.json'),replay=row['replay']))
             and read(folder/'start.json')==read(folder/'replay.lock')==dict(plan=PLAN,question=pin(q)) and
             read(private/'started.json')==dict(schema=api.VERSION,registration=pin(row['registration'])) and
             pin(d)==pin(read(private/'sealed.json')) and pin(proof)==row['physical'] and proof['states'][0]==trace
             and tape[:280].tobytes()==prefix.tobytes() and tape.shape==(840,7) and tape.dtype==np.dtype('<f4')
             and [sha(tape[:k].tobytes()) for k in (280,560,840)]==proof['commands'] and
             proof['ends']==[v['end']['state'] for v in d['returns']],'changed physical record')
        for k,v in enumerate(d['returns']):
            grant = read(private/f'grant{k}.json')
            need(pin(read(private/f'return{k}.json'))==pin(v) and grant.pop('token')==v['grant']==pin(grant),
                 'grant or return drift')
        for decision in d['decisions']:
            issue = read(private/(decision['field']+'.issued'))
            need(pin(read(private/(decision['field']+'.returned')))==pin(decision) and
                 pin(issue)==pin({k:v for k,v in decision.items() if k not in ('reply','value','wait_ns','ready_ns')}),
                 'decision drift')
    return pin(rows)


def run(root,source,permit):
    preflight()
    need(root.name=='trials' and root.resolve()==root and source.parent!=root.parent and
         pin(read(root.parent/'fixture.permit'))==permit==PLAN and not (root.parent/'STOP').exists(),'not released')
    source_gate.source_check(source,'pilot',PILOT)
    root.mkdir()
    save(root/'grant.json',plan())
    need(control.cpu.g.configure(root)==control.cpu.g.prior()['stack'],'stack drift')
    ids = plan()['ids']
    n = plan()['workers']
    for replay in (False,True):
        rows = []
        with ProcessPoolExecutor(max_workers=n,mp_context=multiprocessing.get_context('spawn'),
                                 initializer=camera.initialize) as pool:
            for pos in range(0,len(ids),n):
                need(not (root.parent/'STOP').exists(),'stopped')
                rows.extend(pool.map(execute,[(root,source,i,replay) for i in ids[pos:pos+n]]))
                print('REPLAY' if replay else 'LIVE',len(rows),flush=True)
        if not replay:
            need(rows==ids,'wrong issuance order')
    save(root/'records.json',rows)
    seal = collect(root,source)
    need(pin(rows)==seal,'unmatched records')
    save(root/'complete.json',seal)
    print('SEALED fixture',len(rows),seal,flush=True)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('phase',choices=['preflight','fixture'])
    cli.add_argument('--root',type=Path)
    cli.add_argument('--source',type=Path)
    cli.add_argument('--permit')
    args = cli.parse_args()
    if args.phase=='preflight':
        preflight()
    else:
        run(args.root,args.source,args.permit)
