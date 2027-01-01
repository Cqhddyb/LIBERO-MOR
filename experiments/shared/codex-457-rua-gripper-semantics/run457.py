"""Organizer-only, no-render paired replay of distinct gripper interventions, no model API."""
from concurrent.futures import ProcessPoolExecutor
import ctypes
import multiprocessing as mp
import os
from pathlib import Path
import sys
from time import perf_counter_ns, sleep

sys.path.insert(0,str(Path(__file__).resolve().parent))
import grip457 as g
import suffix446 as host
from grip457 import a, grip, need, digest, canonical, read, save, sha, source, np

PLAN = '34d9420149d1f08877a82a8b3d4877f17d64fedf778f7ec0d9aef9a0fbc9055c'
rt = a.run.rt


def admission(store):
    plan,tapes = g.build(store)
    need(digest(plan)==PLAN and canonical(plan)==canonical(read(g.HERE/'plan.json')),'not the frozen five sources')
    s,rows = g.verify(plan)
    need(len(tapes)==10 and len(plan['entries'])==15,'tape count')
    return plan,tapes,s,rows


def guard(store):
    rt.physical.resources(store)
    need(not (store/('batch-'+PLAN)/'STOP').exists() and not {'torch','transformers'} & set(sys.modules),
         'stopped or unexpected imports')


def resources(store):
    for _ in range(3):
        guard(store)
        mem = (ctypes.c_uint64*8)()
        mem[0] = ctypes.sizeof(mem)
        need(ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)) and mem[2]>11*2**30,'host not ready')
        sleep(1)


def apply(folder,s,job,entry,stack):
    """Do not read an observation for feedback or make a camera. A fixed command intervention only."""
    need(read(folder/'treatment.json')==entry and g.stack()==stack,'treatment/stack mismatch')
    tape = (folder/'sent.bin').read_bytes()
    need(len(tape)==280*28 and sha(tape)==entry['change']['commands'],'unregistered tape')
    with rt.scene(folder,s,job,False) as (m,start,_,_):
        from robosuite.models.grippers.panda_gripper import PandaGripper
        robot, = m.env.env.robots
        need(type(robot.gripper) is PandaGripper and robot.gripper.dof==1 and robot.gripper.speed==.01 and
             robot.controller.control_dim==6 and not m.env.env.has_renderer and not m.env.env.has_offscreen_renderer,
             'expected a six-axis arm, single Panda gripper and no renderer')
        cap = rt.Capture(m,10)
        then = perf_counter_ns()
        for row in np.frombuffer(tape,'<f4').reshape(280,7):
            need(perf_counter_ns()-then<a.task.WALL_NS,'wall budget')
            cap.step(row)
        elapsed = perf_counter_ns()-then
        actual = b''.join(cap.actions)
        motion = dict(key=job['key'],start=digest(start),signals=cap.signals,delivered=[b['applied'] for b in cap.blocks],
                      sim_us=round((float(m.d.time)-m.time)*1e6),**cap.result())
    need(0<elapsed<a.task.WALL_NS and motion['sim_us']==14000000 and actual==tape,'clock or delivery mismatch')
    rt.physical.put(folder/'applied.bin',actual)
    return dict(motion=motion,blocks=cap.blocks,elapsed_ns=elapsed)


def unique(plan):
    return [r for n,r in enumerate(plan['entries']) if r['owner']==['treatment',n]]


def check_unit(entry,row,unit):
    _,j,_,ref = row
    motion,blocks,v = unit['motion'],unit['blocks'],unit['replay']
    need(set(unit)=={'motion','blocks','replay','elapsed_ns'} and set(motion)==set(ref['motion']) and
         motion['key']==entry['key'] and motion['start']==ref['motion']['start'] and
         len(motion['signals'])==280 and motion['commands']==entry['change']['commands'] and
         motion['sim_us']==14000000 and [b['applied'] for b in blocks]==motion['delivered'] and
         0<unit['elapsed_ns']<a.task.WALL_NS and 0<v['replay_ns']<a.task.WALL_NS and
         v['replayed']==digest(motion) and v['attested']==digest([digest(motion),blocks]),'physical receipt drift')
    for b,f in zip(blocks,ref['commitments'],strict=True):
        need(set(b)==set(f) and all(a.valid(x) for x in b.values()) and b['axes']==f['axes'],'arm bytes changed')
    need(len(blocks)==28 and j['role']==entry['role'] and entry['witness']==digest(ref),'wrong source')
    a.host.judge(motion['signals'],j['role'])


def collect(store,plan,tapes,s,rows):
    output = []
    for entry in unique(plan):
        row = rows[entry['index']]
        folder = store/entry['key']
        need(folder.resolve(strict=True)==folder and read(folder/'issued.spent')==entry['key'] and
             read(folder/'treatment.json')==entry and sha((folder/'input.bddl').read_bytes())==row[1]['bddl'],
             'inconsistent assignment')
        actual = (folder/'applied.bin').read_bytes()
        need(tapes[entry['key']]==actual==(folder/'sent.bin').read_bytes(),'command tape drift')
        unit = read(folder/'measured.json')
        need(read(folder/'replay.spent')==a.run.token(unit),'replay permit drift')
        unit['replay'] = read(folder/'verified.json')
        check_unit(entry,row,unit)
        x = np.frombuffer(actual,'<f4').reshape(280,7)
        change = entry['change']
        need(grip.verify(g.bytes_in(store,s,row),x,change['mode'])==change,'incorrect channel transform')
        for b,part in zip(unit['blocks'],np.split(x,28),strict=True):
            need([grip.commitment(z) for z in (part,part[:,:6],part[:,6])]==[b['applied'],b['axes'],b['grip']],
                 'applied channel drift')
        output.append(unit)
    return dict(plan=PLAN,units=output)


def issue(store,grant):
    plan,tapes,s,rows = admission(store)
    g.fresh(store,plan)
    need([r['key'] for r in unique(plan)]==plan['unique_treatments'] and grant['plan']==PLAN and
         grant['runner']==source(Path(__file__).resolve()),'bad organizer release')
    resources(store)
    batch = rt.rt.reserve(store,'batch-'+PLAN)
    save(batch/'launch.spent',grant)
    host.configure(batch)
    opts = dict(max_workers=1,mp_context=mp.get_context('spawn'),initializer=host.sim.initialize,
                initargs=(batch,host.sim.locked()))
    with ProcessPoolExecutor(**opts) as live,ProcessPoolExecutor(**opts) as separate:
        for n,entry in enumerate(unique(plan)):
            row = rows[entry['index']]
            j = dict(row[1],key=entry['key'])
            host.capacity(store,lambda:guard(store))
            f = rt.rt.reserve(store,j['key'])
            save(f/'issued.spent',j['key'])
            save(f/'treatment.json',entry)
            rt.physical.put(f/'sent.bin',tapes[j['key']])
            print('fixed intervention',n+1,entry['model'],entry['role'],entry['change']['mode'],flush=True)
            first,u = live.submit(rt.invoke,plan['host'],apply,f,s,j,entry,plan['stack']).result(timeout=220)
            save(f/'measured.json',u)
            token = a.run.token(u)
            host.capacity(store,lambda:guard(store))
            save(f/'replay.spent',token)
            second,v = separate.submit(rt.invoke,plan['host'],rt.replay,f,s,j,10,token).result(timeout=220)
            need(first!=second,'same replay process')
            save(f/'verified.json',v)
            check_unit(entry,row,dict(u,replay=v))
            print('verified',n+1,flush=True)
    guard(store)
    evidence = collect(store,plan,tapes,s,rows)
    save(batch/'evidence.json',evidence)
    return digest(evidence)
