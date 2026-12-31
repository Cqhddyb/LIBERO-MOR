"""Trusted local organizer only. No command line, arbitrary program loader or scheduler.

For an independently authorized external policy, call run() from a guarded
Python entry point. Only the bytes supplied to `transport` cross to the policy.
"""
from concurrent.futures import ProcessPoolExecutor
import gc
import multiprocessing as mp
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import vla_diag_rua_midreach_host as sdk
from vla_diag_rua_midreach_host import ROOT, Session, host, need, pin, read, sha, task
import run379 as live
from run379 import ref, sim, store
from plan367 import save


def ticket(root,key):
    """Local non-retry guard inside the organizer's permanent participant registry."""
    need(sdk.valid(key) and not (root/'STOP').exists(),'halted or malformed key')
    save(root/(key+'.spent'),key)


def trajectory(m,q,session,camera,guard):
    """The first 16 steps are identical; exactly one tool writes each later step."""
    i,j,event = q
    dy = task.shift(i,task.EVENTS[j+1])[j]
    candidates = {'keep':ref.path(m,j,0),'redirect':ref.path(m,j,dy)}
    trace,chain = {},[]
    def source():
        for t in range(task.scene.TICKS):
            guard()
            if t==task.BEFORE:
                session.observe(t,camera)
                trace.update(ref.intervene(m,i,event))
            if t==task.RETURN:
                trace['resume'] = m.state()
                expected = host.controls()[q]['keep']['trace']
                need(all(expected[k]==v for k,v in trace.items()),'invalid physics before routing')
                chosen = session.observe(t,camera)
                need(chosen in task.TOOLS,'no safe route')
            if t<task.RETURN:
                u = next(candidates['keep'])
                need(next(candidates['redirect']).tobytes()==u.tobytes(),'route leaked into prefix')
            else:
                u = next(candidates[chosen])
                if t==task.RETURN:
                    trace['command17'] = sha(u.tobytes())
            guard()
            yield u
            if t<task.RETURN:
                chain.append([sha(u.tobytes()),m.state()])
                if t+1 in (task.BEFORE,task.RETURN):
                    trace['first'+str(t+1)] = pin(chain)
    return source(),trace


def remeasure(unit,q,k,start,tool,expected):
    """Replay the exact native input in a separate, camera-free process."""
    import numpy as np
    i,j,event = q
    data = (unit/'applied.bin').read_bytes()
    need(unit.name==k and sha(data)==expected and read(unit.parent/(pin([sdk.VERSION,'replay',k])+'.spent'))==
         pin([sdk.VERSION,'replay',k]),'replay or commands not issued')
    tape = np.frombuffer(data,dtype='<f4').reshape(task.scene.TICKS,7)
    arm = dict(role=j,event=event,key=k,tool=tool)
    with ref.scene(unit,i,j,start,True) as (m,actual):
        motion,tr,_,_,_,elapsed = ref.execute(m,actual,i,arm,None,tape)
    gc.collect()
    return os.getpid(),motion,tr,elapsed


def episode(root,plan,expected,n,transport,pool):
    import mujoco as mj
    q = sdk.roster()[n]
    k = plan['roster'][n]['key']
    unit = root/k
    unit.mkdir()
    turns = []
    def guard():
        need(not (root/'STOP').exists() and not (root.parent/'STOP').exists(),'halted')
        return session._elapsed()
    def exchange(packet):
        # transport belongs to the evaluator. Never transmit the timeout or identity.
        seconds = (sdk.LIMIT-guard())/1e9
        answer = transport(packet,seconds)
        guard()
        turns.append((packet,answer))
        return answer
    session = Session(plan,expected,n,lambda v:ticket(root,v),exchange)
    start = host.controls()[q]['start']
    with ref.scene(unit,q[0],q[1],start) as (m,actual),mj.Renderer(m.m,height=256,width=256) as camera:
        def rgb():
            return ref.capture(m,camera)[0]
        session.begin(actual)
        source,trace = trajectory(m,q,session,rgb,guard)
        with live.writes(m) as sent:
            motion,actions,_ = sim.execute(m,actual,k,None,source)
        session.observe(task.scene.TICKS,rgb)
        tape = b''.join(sent)
        need(len(turns)==2 and tape==actions.tobytes(),'dispatch mismatch')
    store(unit/'applied.bin',tape)
    for r,(data,answer) in enumerate(turns):
        store(unit/f'question-{r}.bin',data)
        save(unit/f'reply-{r}.json',answer)
    def replay(data):
        tool = session.turns['tool']['value'] or 'keep'
        pid,second,events,ns = pool.submit(remeasure,unit,q,k,start,tool,sha(data)).result(timeout=240)
        need(pid!=os.getpid(),'same-process replay')
        return second,events,ns
    row = session.finish(motion,trace,tape,replay)
    save(unit/'confirmed.json',row)
    return row


def run(plan,expected,registry,admit,transport):
    """Run one approved external panel; this is not a grant to run it.

    Use a durable registry outside the checkout. `admit(policy_sha, ticket_sha)`
    must check live authorization, resources and global consumption. `transport`
    takes (packet_bytes, timeout_seconds) and must enforce the timeout itself.
    Never send the timeout to the participant. Return the independent seal only
    after all records, replay checks and matching denominators have passed.
    """
    sdk.check_plan(plan,expected)
    base = Path(registry).resolve(strict=True)
    need(base.is_dir() and not base.is_relative_to(ROOT) and not (base/'STOP').exists() and
         sys.platform=='win32' and sys.version.split()[0]=='3.10.22' and sys.flags.isolated and
         sys.flags.dont_write_bytecode and Path.cwd().resolve()==ROOT,'unsupported registry or evaluator')
    root = base/('midreach-'+expected)
    root.mkdir(exist_ok=False)
    save(root/'registration.json',plan)
    ref.host.initialize(root)
    records = []
    with ProcessPoolExecutor(max_workers=1,mp_context=mp.get_context('spawn'),initializer=ref.host.initialize,
                             initargs=(root,)) as pool:
        for n,item in enumerate(plan['roster']):
            need(not (base/'STOP').exists() and not (root/'STOP').exists() and
                 admit(plan['policy'],item['key']) is True,'no admission')
            records.append(episode(root,plan,expected,n,transport,pool))
            gc.collect()
    doc = dict(plan=plan,records=records)
    seal = pin(doc)
    sdk.external(doc,expected,seal)
    save(root/'ledger.json',doc)
    return seal
