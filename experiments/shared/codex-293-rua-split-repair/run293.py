"""A controlled physical intervention. The controller is privileged and never a policy under test."""
import argparse
import asyncio
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import gc
import multiprocessing
import os
from pathlib import Path
import sys
import traceback
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-289-rua-handback-frames'))
import run289 as frames
from run289 import original,cpu,need,pin,sha,read,save,encode
from run267 import w,bank,metrics,previous
import vla_diag_rua_split_repair as score
from vla_diag_atlas_rua import ORIGIN

VIEWS = ('66d7dc6528836480dca93465c321a24fec6a091204b78fc3927e7a2b81148792',
         '76da1223a16df6704fdc5ccfed82bbee548abef66ec20f687c6d6ca2878d80ea')
FIRST = 32
WAIT = np.array([0]*6+[-1],dtype='<f4')
GRIP = [-1]*80+[1]*140+[-1]*60


@lru_cache(None)
def roster():
    groups = [original.load(frames.HERE,k) for k in ('pilot','rest')]
    need(tuple(map(pin,groups))==VIEWS and pin(frames.roster())==
         'eb9944783f3e00b2b33b89576c7224098c5c15a3d2b162550d9b666473c0ec6b','wrong frame bank')
    jobs = []
    for t,v in zip(frames.roster(),groups[0]+groups[1],strict=True):
        frames.check.verify(t,v,v['states'])
        j = original.job(t['source']['index'])
        jobs.extend(score.orders(t,v['views'][1],j['slot'],j['scene'],j['reset'],j['goal']))
    need(len(jobs)==len({t['key'] for t in jobs})==1200 and all((t['slot']<4)==(i<FIRST)
         for i,t in enumerate(jobs)),'unexpected or repeated ticket')
    return jobs


def order(phase,pilot=None):
    need((phase=='pilot' and pilot is None) or (phase=='rest' and score.valid(pilot)),'unsealed pilot')
    return dict(plan=pin(roster()),phase=phase,pilot=pilot,workers=16,
                ids=list(range(FIRST) if phase=='pilot' else range(FIRST,len(roster()))))


def assignment(t):
    opposite = score.GOALS[1-score.GOALS.index(t['branch'])]
    return (opposite if t['arm'] in ('regrasp_a','both') else None,
            opposite if t['arm'] in ('reroute_b','both') else t['branch'])


def plan(rec,scene,goal,obj):
    """Use only the selected object, with its *present* geometry, never reset geometry."""
    if goal is None:
        return None
    item,receiver = scene.assignments(goal)[obj]
    robot = rec.native.robots[0]
    quat = rec.d.xquat[rec.m.body(robot.robot_model.eef_name).id].copy()
    points,_ = w.geo.boxes(rec.m,rec.d,rec.bodies[bank.inst(item)])
    centre,dims = w.geo.bounds(points)
    if not (.01<dims[2]<.16 and .01<min(dims[:2])<.13):
        return None
    site = rec.m.site(bank.inst(receiver)+'_contain_region').id
    dst = rec.d.site_xpos[site,:2].copy()
    path = w.path(item,centre,dims,dst,receiver,quat)
    need(len(path)==14 and np.isfinite(path).all(),'bad plan')
    return None if np.any(abs(np.asarray(path)[:,:3]-ORIGIN)>1) else path


def modes(t,u):
    need(u.shape==(840,7) and u.dtype==np.dtype('<f4') and np.isfinite(u).all() and np.max(abs(u))<=1,
         'continuous commands')
    labels = []
    for q,goal in enumerate((t['branch'],*assignment(t))):
        part = u[q*280:(q+1)*280]
        if q and np.all(part==WAIT):
            labels.append('idle' if goal is None else 'unsupported')
        else:
            need(goal and np.array_equal(part[:,-1],GRIP),'bad gripper or non-idle control')
            labels.append('move' if q else 'prefix')
    return labels


def episode(env,s,t,prefix,tape):
    rec = previous.Recorder(env,s,t['branch'])
    rec.horizon = 840
    obs = env.env._get_observations()
    actions,states,codes = [],[],[]
    cols = [score.ATOMS.index(k) for k in t['branch'].split('-')]

    def step(u):
        nonlocal obs
        need(u.shape==(7,) and u.dtype==np.float32 and np.isfinite(u).all() and np.max(abs(u))<=1,'command')
        actions.append(u.copy())
        obs,_,_,_ = env.env.step(u.copy())
        w.pc.check_sim_healthy(env)
        states.append(frames.state(env))
        rec.tick(u[-1])
        row = w.pc.atom_codes(env,rec,s)
        need(rec.satisfied[-1]==all(row[k]&1 for k in cols)==bool(env.env._check_success()),'native disagreement')
        codes.append(row)
        return obs

    if tape is not None:
        modes(t,tape)
        need(tape[:280].tobytes()==prefix.tobytes(),'replay prefix mismatch')
    for u in prefix if tape is None else tape[:280]:
        step(u)
    need(len(states)==280 and states[-1]==t['handback'],'not the measured hand-back')
    for obj,goal in enumerate(assignment(t)):
        if tape is not None:
            for u in tape[280*(obj+1):280*(obj+2)]:
                step(u)
        else:
            path = plan(rec,s,goal,obj)
            if path is None:
                for _ in range(280):
                    step(WAIT)
            else:
                api = w.pc.Exam('return and route',obs,step,budget=280,rgb=False)
                need(len(asyncio.run(w.pc.execute(api,path)))==14,'incomplete skill')
        need(len(states)==280*(obj+2),'transfer overrun')
    u = np.asarray(actions,dtype='<f4')
    full = metrics.clock_report(rec.clock.fields(),840,None)['full']
    need(full['complete_calls']==0 and abs(full['sim_s']-42.)<1e-6,'clock mismatch')
    wall = rec.clock.wall_ns
    elapsed = [wall[k]-wall[k-280] for k in score.ENDS]
    other = metrics._collateral({bank.inst(bank.BYSTANDER)},rec.poses,rec.robot_touch,rec.fingers,840,set(rec.bodies))
    streams = dict(atoms={name:''.join(map(str,col)) for name,col in zip(score.ATOMS,zip(*codes),strict=True)},
                   fingers={k:''.join(str(m.get(k,0)) for m in rec.fingers) for k in sorted(rec.bodies)},collateral=other)
    data = dict(commands=[sha(u[:k].tobytes()) for k in score.ENDS],states=[pin(states[:k]) for k in score.ENDS],
                ends=[states[k-1] for k in score.ENDS],modes=modes(t,u),sim_us=round(full['sim_s']*1e6),
                events=[w.event(rec,bank.inst(obj),i) for i,obj in enumerate((s.a,s.a,s.b))],streams=streams)
    return data,u,elapsed


def evidence(source,i):
    t = roster()[i]
    src,prior = frames.original_evidence(source,frames.roster()[i//4])
    j = original.job(t['source']['index'])
    need(t['source']==frames.roster()[i//4]['source'] and prior['physical']['reset']==j['reset']==t['reset'],
         'different parent')
    raw = np.load(src/'actions.npy',allow_pickle=False)
    need(raw.shape==(560,7) and raw.dtype==np.float32 and sha(raw.tobytes())==t['source']['commands'] and
         sha(raw[:280].tobytes())==t['source']['prefix'],'source commands drift')
    return t,j,src,prior['physical'],raw[:280].copy()


def execute(args):
    root,source,i,replay = args
    t,j,src,old,prefix = evidence(source,i)
    folder = root/t['key']
    config = root/('pilot' if i<FIRST else 'rest')/'config'
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and 'torch' not in sys.modules and
         os.environ.get('LIBERO_CONFIG_PATH')==str(config) and (config/'config.yaml').is_file(),'unsafe runtime')
    if replay:
        need(read(folder/'ticket.json')==t,'wrong replay ticket')
        save(folder/'replay.lock',t)
    else:
        folder.mkdir()
        save(folder/'ticket.json',t)
    env = None
    try:
        env,scene = original.handover(j,src,True)
        s = original.vocabulary(scene,j['goal'])
        tape = np.load(folder/'actions.npy',allow_pickle=False) if replay else None
        data,u,dt = episode(env,s,t,prefix,tape)
        if not replay:
            with (folder/'actions.npy').open('xb') as f:
                np.save(f,u,allow_pickle=False)
            save(folder/'primary.json',dict(physical=data,elapsed_ns=dt))
            return t['key']
        primary = read(folder/'primary.json')
        need(u.tobytes()==tape.tobytes() and encode(primary['physical'])==encode(data),'replay drift')
        row = dict(primary,ticket=t,replay=pin(data))
        score.verify(t,row,list(map(bank.inst,s.objects)),old)
        save(folder/'receipt.json',row)
        return row
    except BaseException:
        with (folder/'error.txt').open('x',encoding='utf8') as f:
            f.write(traceback.format_exc())
        raise
    finally:
        if env is not None:
            env.close()
        del env
        gc.collect()


def collect(root,grant,source):
    folder = root/grant['phase']
    need(encode(read(folder/'assigned.json'))==encode(grant)==encode(read(root.parent/(grant['phase']+'.permit'))),
         'different grant')
    rows = read(folder/'records.json')
    need(pin(rows)==read(folder/'complete.json'),'unsealed')
    for row,i in zip(rows,grant['ids'],strict=True):
        t,j,src,old,prefix = evidence(source,i)
        dst = root/t['key']
        d = row['physical']
        score.verify(t,row,list(map(bank.inst,original.api.SCENES[t['scene']].objects)),old)
        tape = np.load(dst/'actions.npy',allow_pickle=False)
        need(encode(t)==encode(read(dst/'ticket.json'))==encode(read(dst/'replay.lock')) and
             not (dst/'error.txt').exists() and encode(row)==encode(read(dst/'receipt.json')) and
             encode(read(dst/'primary.json'))==encode(dict(physical=d,elapsed_ns=row['elapsed_ns'])) and
             modes(t,tape)==d['modes'] and tape[:280].tobytes()==prefix.tobytes() and
             [sha(tape[:k].tobytes()) for k in score.ENDS]==d['commands'] and
             sha((src/'episode.bddl').read_bytes())==j['bddl'],'evidence changed')
    for i in range(0,len(rows),4):
        score.crossed(rows[i:i+4])
    return rows


def preflight():
    frames.preflight()
    need(tuple(w.pc.ATOMS)==score.ATOMS and w.pc.N==280 and w.STEPS==560,'controller changed')
    print('REPAIR',pin(roster()),len(roster()),flush=True)


def run(root,source,phase,pilot,permit):
    preflight()
    grant = order(phase,pilot)
    need(root.name=='trials' and root.resolve()==root and source.name=='trials' and source.resolve()==source and
         root.parent!=source.parent and pin(grant)==permit==pin(read(root.parent/(phase+'.permit'))),'authorization')
    if phase=='pilot':
        root.mkdir()
    else:
        need(pin(collect(root,order('pilot'),source))==pilot,'pilot drift')
    session = root/phase
    session.mkdir()
    save(session/'assigned.json',grant)
    need(cpu.g.configure(session)==cpu.g.prior()['stack'],'changed simulator stack')
    ids = grant['ids']
    need(not any((root/roster()[i]['key']).exists() or (root/roster()[i]['key']).is_symlink() for i in ids),
         'prior issuance')
    n = grant['workers']
    for replay in (False,True):
        results = []
        with ProcessPoolExecutor(max_workers=n,mp_context=multiprocessing.get_context('spawn')) as pool:
            for offset in range(0,len(ids),n):
                batch = ids[offset:offset+n]
                results.extend(pool.map(execute,[(root,source,i,replay) for i in batch]))
                print('REPLAY' if replay else 'PRIMARY',len(results),flush=True)
        if not replay:
            need(results==[roster()[i]['key'] for i in ids],'wrong primary order')
    save(session/'records.json',results)
    save(session/'complete.json',pin(results))
    print('SEALED',phase,len(results),pin(collect(root,grant,source)),flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('phase',choices=('preflight','pilot','rest'))
    for k in ('root','source'):
        p.add_argument('--'+k,type=Path)
    p.add_argument('--permit')
    p.add_argument('--pilot')
    args = p.parse_args()
    if args.phase=='preflight':
        preflight()
    else:
        run(args.root,args.source,args.phase,args.pilot,args.permit)
