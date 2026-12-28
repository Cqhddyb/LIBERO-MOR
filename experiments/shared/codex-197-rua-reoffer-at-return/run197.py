"""Physical continuations only. No supervisor answer or original outcome reaches the skill."""
import argparse
import gc
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

import plan197 as p
from plan197 import anchor, bank, check, encode, host, images, need, read, save, sha, task, ticket
from run194 import admission, base, clock_report, configure, exclusive, gate, prior, sim, verify_assets


def control(env,t,client,history,job,m,*,chunk=10,publish=None):
    e = env.env
    retry = job['branch']=='retry'
    if retry:
        client.reset()
    if publish is not None:
        need(callable(publish) and not retry and client is None and chunk==10 and 'rgb' not in m,
             'only new holds can publish an unmeasured return')
    else:
        keys = sim.channels(client.spec)
        need(client.spec['uses_language'] and len(keys)==5 and client.spec['native_replan_horizon']==chunk,
             'unexpected retry policy')
    raw = e._get_observations()
    target = bank.inst(t.scene.assignments(t.goal)[0][0])
    bid = e.obj_body_id[target]
    j2 = int(e.robots[0]._ref_joint_pos_indexes[1])
    states,positions,joints,window,rgb = [],[],[],[],[]
    rec = sim.TransferRecorder(env,t.scene_id,t.goal,560)
    z0 = float(rec.d.xpos[bid,2])

    def state():
        return sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes())

    at_return = []

    def boundary():
        need(len(states)==280 and sha(encode(states))==m['prefix']['states'] and state()==m['prefix']['end'],
             'physical history mismatch')
        views = [np.flipud(env.sim.render(width=256,height=256,camera_name=c)).copy()
                 for c in images.admission.camera.VIEWS]
        rgb.extend(sha(view.tobytes()) for view in views)
        if publish is None:
            need(rgb==m['rgb'],'different supervisor inputs')
        else:
            publish(at_return.pop(),views)
        need(state()==states[-1],'altered hand-back')

    tail = []

    def predict(obs,text):
        view = {k:obs[k] for k in keys}
        view['instruction'] = text
        stamp = sha(gate.packet(view,client.spec))
        if len(states)==280 and (chunk==12 or 'first_input' in job):
            need(stamp==job['first_input'],'first retry request differs across controllers')
        actions,_ = rec.clock.synchronous(client.predict,view)
        if len(states)+chunk>560:
            tail.extend(actions[560-len(states):].tolist())
        return stamp,actions

    def step(u):
        grip = float(u[-1])
        obs,_,_,_ = e.step(u)
        sim.check_sim_healthy(env)
        states.append(state())
        if publish is not None and len(states)==280:
            at_return.append(obs)
        if len(states)<=20:
            positions.append(rec.d.xpos[bid].copy().tolist())
            joints.append(float(rec.d.qpos[j2]))
        if len(states)>550:
            window.append(sim.atom_codes(env,rec,t.scene))
        rec.tick(grip)
        return obs

    tape,wire = host.execute(t.prompt,raw,step,history,job['branch'],boundary,predict if retry else None,chunk=chunk)
    proc = rec.finish()
    clock = proc.pop('clock')
    before = dict(touched=any(target in tick for tick in rec.robot_touch[:10]),
                  grasped=any(k<=10 for k in proc['stable_grips'][target]),
                  lifted_30mm=bool(max(v[2]-z0 for v in positions[:10])>=.03))
    physical = dict(process=proc,endpoint=sim.terminal_readout(window,None),pretrigger=before,actuation=None,
                    commands_sha256=wire['commands'],states_sha256=sha(encode(states)),end=states[-1])
    private = dict(states=states,j2_rad=joints,xyz=positions,clock=rec.clock.fields())
    if chunk==12:
        need(len(tail)==8,'missing unexecuted commands')
        private['unexecuted'] = tail
    return tape,dict(physical=physical,wire=wire,clock=clock,prefix=m['prefix'],rgb=rgb,private=private)


def replay(root,i,*,panel=p,chunk=10):
    job,m = panel.anchor(i)
    t,h,_ = task(job['index'])
    tag = panel.ticket(i)
    replay_motion(root/tag['key'],tag,job,m,t,h,chunk=chunk)


def replay_motion(path,tag,job,m,t,h,*,chunk):
    """Independent CPU motion and timing audit for one pre-bound continuation."""
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and not any(os.environ.get(k) for k in
         ('ATLAS_POLICY_DEVICE','ATLAS_MOLMO','MUJOCO_EGL_DEVICE_ID')) and read(path/'attempt.json')==tag,'CPU only')
    save(path/'replay.lock',tag['key'])
    tape = np.load(path/'actions.npy',allow_pickle=False)
    env = admission.handover(t,path,None,h)
    try:
        actions,physical,detail,online = sim.episode(env,t,560,replay=tape)
    finally:
        env.close()
    primary = read(path/'primary.json')
    stamps = primary['private'].pop('clock')
    clock = clock_report(stamps,560,physical['process']['terminal']['strict_first'])
    wire = primary['wire']
    host.verify(wire,job['branch'],m['prefix']['commands'],chunk=chunk)
    if chunk==12:
        tail = np.array(primary['private'].pop('unexecuted'),dtype=np.float32)
        need(tail.shape==(8,7) and np.isfinite(tail).all() and np.max(abs(tail))<=1 and
             host.digest(np.vstack((tape[-4:],tail)))==wire['queries'][-1]['native'],
             'changed or resubmitted native tail')
    need(online is None and actions.tobytes()==tape.tobytes() and encode(primary['physical'])==encode(physical) and
         encode(primary['private'])==encode(detail) and encode(clock)==encode(primary['clock']) and
         primary['prefix']==m['prefix']==dict(commands=host.digest(tape[:280]),states=sha(encode(detail['states'][:280])),
                                            end=detail['states'][279]) and primary['rgb']==m['rgb'] and
         wire['commands']==host.digest(tape) and wire['suffix']==host.digest(tape[280:]) and
         wire['previous_grip']==host.digest(tape[279:280,6]) and wire['last_grip']==host.digest(tape[-1:,6]) and
         stamps['requests_ns']==stamps['blocked_ns'],'replay or hand-back drift')
    if job['branch']=='hold':
        need(not np.any(tape[280:,:6]) and tape[280:,6].tobytes()==280*tape[279,6].tobytes(),'wrong direct suffix')
    for q,(a,b) in zip(wire['queries'],stamps['requests_ns'],strict=True):
        f = q['frame']
        need(stamps['wall_ns'][f]<=a<b<=stamps['wall_ns'][f+1] and q['applied']==host.digest(tape[f:f+chunk]),
             'unbilled or changed retry response')
    save(path/'replay.json',dict(key=tag['key'],digest=sha(encode(physical))))


def inspect(root,i,*,panel=p):
    tag = panel.ticket(i)
    path = root/tag['key']
    doc = read(path/'receipt.json')
    need(read(path/'attempt.json')==tag and read(path/'replay.lock')==tag['key'] and
         read(path/'replay.json')==dict(key=tag['key'],digest=doc['replay']),'missing continuation audit')
    panel.check(i,doc)
    return doc


FIRST = '5ae10a92fafbbc82d36966dc074cc76ea7b18cbe89bcd95ee2aaae5f98ec7e6a'


def first_hold(old):
    # The original process failed in the public reader AFTER it had closed the CPU receipt.
    # Re-read it in place. An incomplete first attempt would make continuation inadmissible.
    session = old/'session--1'
    need({x.name for x in old.iterdir()}=={ticket(0)['key'],session.name} and
         read(session/'assigned.json')==dict(roster=p.locked()[1],slots=p.slots(-1)) and
         not (session/'complete.json').exists() and not (session/'receipts.json').exists() and
         sha(encode(read(session/'synthetic.json')))==p.molmo.PROFILE,'unexpected previous attempts')
    doc = inspect(old,0)
    need(sha(encode(doc))==FIRST and encode(doc)==encode(read(p.HERE/'first_hold.json')),'changed first receipt')
    return doc


PILOT = 'b3e0cbfa419289306ad449398f1cd6997729f8347412e378b0a5de0e3beb52c9'


def sealed_pilot(old,tail):
    first = first_hold(old)
    session = tail/'session--1'
    ids = p.slots(-1)[1:]
    need({x.name for x in tail.iterdir()}=={session.name,*(ticket(i)['key'] for i in ids)} and
         read(session/'assigned.json')==dict(roster=p.locked()[1],slots=ids) and
         not (session/'complete.json').exists() and not (session/'receipts.json').exists() and
         sha(encode(read(session/'synthetic.json')))==p.molmo.PROFILE,'unexpected pilot continuation')
    docs = [first]+[inspect(tail,i) for i in ids]
    need(sha(encode(docs))==PILOT and encode(docs)==encode(read(p.HERE/'pilot.json')),'changed original pilot')
    return PILOT


def remaining(shard):
    need(shard!=-1,'pilot already executed')
    return p.slots(shard)


def run_one(root,i,client,gpu,egl,history):
    need(i not in p.slots(-1),'pilot is read-only')
    issue(root,i,client,gpu,egl,history,panel=p,chunk=10,runner=__file__)


def issue(root,i,client,gpu,egl,history,*,panel,chunk,runner):
    if panel is p:
        need(chunk==10 and i not in p.slots(-1),'original pilot is read-only')
    else:
        need(chunk==panel.CHUNK==12,'unregistered continuation')
    job,m = panel.anchor(i)
    t,h,_ = task(job['index'])
    tag = panel.ticket(i)
    need(exclusive(client,gpu) and host.digest(history)==m['prefix']['commands'],'shared device or wrong history')
    path = root/tag['key']
    path.mkdir()
    save(path/'attempt.json',tag)
    env = admission.handover(t,path,egl,h)
    try:
        tape,doc = control(env,t,client,history,job,m,chunk=chunk)
    finally:
        env.close()
        del env
        gc.collect()
    with (path/'actions.npy').open('xb') as f:
        np.save(f,tape,allow_pickle=False)
    save(path/'primary.json',doc)
    child = dict(os.environ,CUDA_VISIBLE_DEVICES='')
    for k in ('MUJOCO_EGL_DEVICE_ID','ATLAS_POLICY_DEVICE','ATLAS_MOLMO','ATLAS_TBD','ATLAS_QWEN','ATLAS_TBD_SOURCE'):
        child.pop(k,None)
    subprocess.run([sys.executable,'-B',str(Path(runner).resolve()),'--replay',str(root),'--slot',str(i)],
                   timeout=240,env=child,check=True)
    doc.pop('private')
    doc.update(ticket=tag,replay=sha(encode(doc['physical'])),exclusive_at_end=exclusive(client,gpu))
    save(path/'receipt.json',doc)
    inspect(root,i,panel=panel)
    print('VERIFIED',i,doc['replay'],flush=True)


def run(args):
    root = args.run.resolve()
    sources = {k:getattr(args,k).resolve(strict=True) for k in images.p.PINS}
    need(all(not root.is_relative_to(d) and not d.is_relative_to(root) for d in sources.values()),'output overlap')
    old = args.previous.resolve(strict=True)
    need(not root.is_relative_to(old) and not old.is_relative_to(root),'previous path overlap')
    tail = args.tail.resolve(strict=True)
    need(not root.is_relative_to(tail) and not tail.is_relative_to(root),'pilot path overlap')
    need(sealed_pilot(old,tail)==args.pilot,'wrong pilot')
    ids = remaining(args.shard)
    root.mkdir(exist_ok=True)
    session = root/f'session-{args.shard}'
    session.mkdir()
    need(configure(session)==prior()['stack'] and verify_assets()==124,'stack or asset drift')
    need(all(not (root/ticket(i)['key']).exists() for i in ids),'issued or incomplete')
    histories = {j:images.tape(sources[task(j)[2]['source']],j) for j in sorted({i//2 for i in ids})}
    save(session/'assigned.json',dict(roster=p.locked()[1],slots=ids))
    with base.sim.exclusive_device(args.gpu) as egl, \
         base.sim.policy_worker(gate.ENTRY,args.worker_python,args.dependencies) as client:
        profile = gate.profile(client,args.gpu)
        save(session/'synthetic.json',profile)
        need(sha(encode(profile))==p.molmo.PROFILE,'retry worker layer changed')
        for i in ids:
            run_one(root,i,client,args.gpu,egl,histories[i//2])
    docs = [inspect(root,i) for i in ids]
    save(session/'receipts.json',docs)
    pin = sha(encode(docs))
    save(session/'complete.json',pin)
    print('SEALED',args.shard,len(ids),pin,flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run',type=Path)
    mode.add_argument('--replay',type=Path)
    for k in ('tbd','molmo','worker-python','previous','tail'):
        ap.add_argument('--'+k,type=Path)
    ap.add_argument('--slot',type=int)
    ap.add_argument('--gpu',type=int)
    ap.add_argument('--shard',type=int,choices=range(p.SHARDS))
    ap.add_argument('--dependencies')
    ap.add_argument('--pilot')
    args = ap.parse_args()
    if args.replay:
        replay(args.replay.resolve(),args.slot)
    else:
        run(args)
