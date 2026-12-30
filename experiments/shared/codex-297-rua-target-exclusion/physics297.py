"""Run both delegation choices from the same start. Reuse neither simulator nor commands across starts."""
import argparse
import asyncio
import gc
import os
from pathlib import Path
from time import perf_counter_ns as clock
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import capture297 as c
from capture297 import p, np, mp, ProcessPoolExecutor, reset, pin, sha, need, write, read
import read297 as audit
import robot_witness as rw
from robot_witness import pc
from vla_diag_atlas_metrics import score

N = audit.N


def skill(rec,scene,side):
    """A privileged, side-addressed controller. No instruction, evaluation target or answer."""
    y0 = rec.native.workspace_offset[1]
    y = [float(rec.d.xpos[rec.bodies[p.bank.inst(n)],1]-y0) for n in (scene.a,scene.b)]
    need(min(y)<-.05 and max(y)>.05,'not one per side')
    which, = [i for i,v in enumerate(y) if p.SIDES[int(v>0)]==side]
    plan, = rw.commands(rec,scene,'ab'[which]+'r')
    return plan


def events(rec,objects,status):
    names = list(map(p.bank.inst,objects))
    motion,within = [],[]
    for n in names:
        poses = np.array(rec.poses[n])
        shift = poses[1:,:3]-poses[0,:3]
        axis = poses[:,3:]
        axis = axis/np.linalg.norm(axis,axis=1,keepdims=True)
        mm = 1000*np.linalg.norm(shift,axis=1).max()
        tilt = np.rad2deg(np.arccos(np.clip(axis@axis[0],-1,1))).max()
        within.append(bool(mm<=10+1e-9 and tilt<=10+1e-9))
        if n in names[:2]:
            motion.append(''.join('0' if z<.03 else '2' if np.linalg.norm([x,y])>=.10 else '1' for x,y,z in shift))
    return dict(fingers=[''.join(str(f.get(n,0)) for f in rec.fingers) for n in names],
                contacts=[''.join(str(int(n in f)) for f in rec.robot_touch) for n in names],
                goal=[''.join(str(int(z)) for z in xs) for xs in status],motion=motion,within=within)


def trajectory(env,scene,side,view,tape):
    rec = pc.TransferRecorder(env,scene.id,'ar',N)
    initial = env.env._get_observations()
    states,actions,second = [],[],[]
    other = scene.detail('br')['predicates'][0]
    def advance(u):
        need(u.shape==(7,) and u.dtype==np.float32 and np.isfinite(u).all() and np.abs(u).max()<=1,'command')
        command = u.copy()
        actions.append(command.copy())
        obs,_,_,_ = env.env.step(command)
        need(command.tobytes()==actions[-1].tobytes(),'changed API action')
        pc.check_sim_healthy(env)
        states.append(sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes()))
        rec.tick(u[-1])
        second.append(bool(env.env._eval_predicate(other)))
        return obs
    start = clock()
    returns = None
    if tape is None:
        api = pc.Exam('transfer from '+side,initial,advance,budget=N,rgb=False)
        returns = asyncio.run(pc.execute(api,skill(rec,scene,side)))
        need(returns==audit.RECEIPTS,'broken receipts')
    else:
        need(tape.shape==(N,7) and tape.dtype==np.float32,'bad tape')
        for u in tape:
            advance(u)
    elapsed = clock()-start
    u = np.array(actions,dtype='<f4')
    need(len(states)==N and u.shape==(N,7) and np.array_equal(u[:,-1],[-1]*80+[1]*140+[-1]*60),'horizon')
    status = [rec.satisfied,second]
    projection = events(rec,scene.objects,status)
    process,scores = [],[]
    for i,n in enumerate((scene.a,scene.b)):
        proc = score(scene.id,'ab'[i]+'r',horizon=N,goal_met=status[i],fingers=rec.fingers,
                     executed_gripper=rec.gripper,poses=rec.poses,robot_touch=rec.robot_touch,clock=rec.clock.fields())
        elapsed_sim = proc.pop('clock')['full']['sim_s']
        need(abs(elapsed_sim-14)<1e-6,'simulation time')
        process.append(proc)
        term = proc['terminal']
        v = audit.recount(projection,i)
        g,lift,carry = rw.event(rec,p.bank.inst(n),0)
        need(g==term['grasp_first']==v['grip'] and (lift,carry)==(v['lift'],v['carry']) and
             all(v[k]==term[k] for k in ('strict','strict_first','strict20','other_run3')) and
             v['tolerant']==proc['quality']['tolerant'],'events')
        scores.append(v)
    data = dict(view=pin(view),ticks=N,us=round(elapsed_sim*1e6),events=projection,scores=scores,
                actions=sha(u.tobytes()),states=pin(states),process=pin(process),
                contacts=pin([rec.fingers,rec.robot_touch]))
    return data,returns,u,elapsed


def one(args):
    root,ticket,job,view,replay = args
    key = pin(ticket)
    folder = root/key
    if not replay:
        folder.mkdir()
        write(folder/'issued.json',ticket)
    base = folder/('repeat' if replay else 'primary')
    base.mkdir()
    need(read(folder/'issued.json')==ticket and ticket['key']==job['key'] and ticket['view']==pin(view),'issuance')
    env,_ = c.handover(job,base,view)
    try:
        tape = np.load(folder/'actions.npy',allow_pickle=False) if replay else None
        data,returns,actions,elapsed = trajectory(env,p.scene(job),ticket['side'],view,tape)
        write(base/'physical.json',data)
        write(base/'wall.json',dict(command_block_ns=elapsed))
        if not replay:
            with (folder/'actions.npy').open('xb') as f:
                np.save(f,actions,allow_pickle=False)
            write(base/'returns.json',returns)
            return key
        need(data==read(folder/'primary/physical.json'),'replay mismatch')
        row = dict(ticket=key,physical=data,returns=read(folder/'primary/returns.json'),replay=pin(data))
        write(folder/'complete.json',row)
        return row
    finally:
        env.close()
        del env
        gc.collect()


def run(root,name,order,seal,workers):
    phase,jobs,views = audit.panel(name)
    tickets = audit.order(name,seal)
    need(pin(tickets)==order,'ticket set differs')
    if phase=='partial':
        import missing297
        missing297.private_check(root/'views',*missing297.accepted())
        need(read(root/'choose-partial/complete.json')==read(p.HERE/'partial-choices.json'),'changed choice ledger')
    else:
        need(views==c.collect(root/'views',phase),'wrong sensor data')
    vmap = {r['key']:r for r in views}
    jmap = {j['key']:j for j in jobs}
    rw.geo.jaw.verify_robot()
    folder = root/'branches'
    phase_dir = folder/name
    need(not any((folder/pin(t)).exists() for t in tickets),'duplicate')
    phase_dir.mkdir(parents=True)
    need(reset.configure(phase_dir)==p.STACK,'simulator')
    write(phase_dir/'order.json',tickets)
    for replay in (False,True):
        work = [(folder,t,jmap[t['key']],vmap[t['key']],replay) for t in tickets]
        rows = []
        with ProcessPoolExecutor(max_workers=min(workers,len(tickets)),mp_context=mp.get_context('spawn')) as pool:
            for i,r in enumerate(pool.map(one,work),1):
                print('REPLAY' if replay else 'PRIMARY',i,len(work),flush=True)
                rows.append(r)
    verified = audit.verify(name,rows,seal)
    write(phase_dir/'complete.json',rows)
    print('SEALED',name,verified,flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('phase',choices=('pilot','train_rest','partial_pilot','partial_rest'))
    ap.add_argument('--order',required=True)
    ap.add_argument('--seal',required=True)
    ap.add_argument('--workers',type=int,choices=range(1,5),default=2)
    args = ap.parse_args()
    run(args.root.resolve(),args.phase,args.order,args.seal,args.workers)
