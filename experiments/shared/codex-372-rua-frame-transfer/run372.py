"""One-use, local, no-render execution. Never run a policy or regenerate controls on replay."""
import argparse
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from contextlib import contextmanager
import gzip
import multiprocessing as mp
import os
from pathlib import Path
import sys
from threading import Event

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read372 as audit
from read372 import (HERE, LANES, PHASES, enc, env, f, fault, file_sha, need, pin, read, save, sha, task)


def commands(heads,means,slot,observed,mode,proposals):
    """Only slot (declared oracle), public reading or null, and trained data select the head."""
    import numpy as np
    tape = f.select(heads,slot,f.route(observed,means))
    for t in range(task.TICKS):
        u = tape[t*28:(t+1)*28]
        proposals.append(u)
        yield np.frombuffer(fault.apply(mode,t,u),dtype='<f4')


@contextmanager
def witness(m):
    robot = m.env.env
    step = robot.step
    sent,states = [],[]
    info = {}
    def wrapped(u):
        before = u.tobytes()
        out = step(u)
        need(len(before)==28 and u.tobytes()==before,'native step changed bytes')
        sent.append(before)
        states.append(m.state())
        return out
    robot.step = wrapped
    try:
        yield info
        need(len(sent)==len(states)==task.TICKS,'incomplete native step log')
        info.update(sent=sha(b''.join(sent)),prefix=sha(b''.join(sent[:90])),states90=pin(states[:90]),
                    state91=states[90],states=pin(states))
    finally:
        robot.step = step


def write_bytes(folder,name,data):
    with (folder/name).open('xb') as out:
        out.write(data)


def run(folder,c,trained):
    import numpy as np
    key,mode = c['key'],c['mode']
    need(folder.name==key==read(folder/'issued.spent'),'unissued')
    replay = trained is None
    if replay:
        need(read(folder/'replay.spent')==key,'unauthorized replay')
        primary = read(folder/'measured.json')
        raw_tape = (folder/'applied.bin').read_bytes()
        need(sha(raw_tape)==primary['motion']['commands'],'corrupt replay input')
        tape = np.frombuffer(raw_tape,dtype='<f4').reshape(task.TICKS,7)
    with env.scene(folder,c['index'],c['role'],replay) as (m,_,start,raw):
        x = f.eef(raw)
        if not replay:
            heads,means = trained
            proposed = []
            tape = commands(heads,means,c['slot'],fault.observe(mode,x),mode,proposed)
        with witness(m) as step:
            motion,actions,ns = env.sim.execute(m,start,key,None,iter(tape))
        need(step.pop('states')==motion['states'] and step['sent']==motion['commands'],'native step mismatch')
        row = dict(key=key,x_um=x,motion=motion,step=step)
        if replay:
            need(enc(row)==enc({k:primary[k] for k in row}),'independent replay disagrees')
            return os.getpid(),dict(replayed=audit.receipt(row),replay_ns=ns)
        proposal,applied = b''.join(proposed),actions.tobytes()
        row.update(wall_ns=ns,route=dict(observed_um=fault.observe(mode,x),branch=f.route(fault.observe(mode,x),means),
                   proposal=sha(proposal),changed=fault.check(mode,proposal,applied),written=sha(applied)))
        write_bytes(folder,'proposed.bin',proposal)
        write_bytes(folder,'applied.bin',applied)
        return os.getpid(),row


def originals(folder,c,record,data):
    key,mode = c['key'],c['mode']
    need(read(folder/'issued.spent')==read(folder/'replay.spent')==key,'unissued')
    row = read(folder/'confirmed.json')
    measured = read(folder/'measured.json')
    need(enc(row)==enc(record) and enc(measured)==enc({k:v for k,v in row.items() if k not in
         ('replayed','replay_ns')}),'primary drift')
    u = (folder/'proposed.bin').read_bytes()
    v = (folder/'applied.bin').read_bytes()
    route = row['route']
    need(sha((folder/'task.bddl').read_bytes())==task.generate(c['index'],c['role'])[0]['bddl'] and
         u==f.select(data,c['slot'],route['branch']) and sha(u)==route['proposal'] and sha(v)==route['written'] and
         sha(v[:28*90])==row['step']['prefix'] and fault.check(mode,u,v)==route['changed'],'private tape mismatch')


@contextmanager
def halt_others(stop):
    try:
        yield
    except BaseException:
        stop.set()
        raise


def lane(root,p,order,subset,result,data,stop):
    cfg = dict(max_workers=1,mp_context=mp.get_context('spawn'),initializer=env.initialize,initargs=(root,))
    completed = {}
    group = []
    try:
        with ProcessPoolExecutor(**cfg) as primary, ProcessPoolExecutor(**cfg) as verifier, halt_others(stop):
            for c in subset:
                need(not stop.is_set() and not (root/'STOP').exists() and
                     enc(read(HERE/'release.json'))==enc(order) and
                     all(file_sha(HERE/k)==v for k,v in p['sources'].items()) and
                     all(file_sha(f.ROOT/k)==v for k,v in read(HERE/'scope.json')['sources'].items()),'halt or drift')
                key = c['key']
                folder = root/key
                folder.mkdir()
                save(folder/'issued.spent',key)
                pid,row = primary.submit(run,folder,c,(data,result['means'])).result(timeout=240)
                save(folder/'measured.json',row)
                need(enc(row['route'])==enc(audit.route_record(c['mode'],c['slot'],row['x_um'],result)),
                     'unexpected primary command')
                save(folder/'replay.spent',key)
                other,check = verifier.submit(run,folder,c,None).result(timeout=240)
                need(pid!=other,'replay must use a different process')
                row.update(check)
                audit.score(row,c,result)
                save(folder/'confirmed.json',row)
                originals(folder,c,row,data)
                group.append(row)
                completed[key] = row
                if len(group)==4:
                    audit.paired(group)
                    group.clear()
                    print('verified quartet',c['index'],c['role'],flush=True)
        need(not group,'incomplete lane')
        return completed
    except BaseException:
        stop.set()
        raise


def dispatch(root,p,order,data):
    phase = order['phase']
    result = audit.fit()
    root.mkdir(exist_ok=False)
    save(root/'reserved.json',order)
    stop = Event()
    cells = audit.cells(p,phase)
    with ThreadPoolExecutor(max_workers=LANES) as pool:
        futures = [pool.submit(lane,root,p,order,[c for c in cells if c['lane']==k],result,data,stop)
                   for k in range(LANES)]
        complete = {k:r for job in futures for k,r in job.result().items()}
    need(p==audit.lock() and read(HERE/'release.json')==order,'final drift')
    summary = audit.recount(p,phase,[complete[k] for k in order['keys']])
    save(root/'complete.json',summary)
    print('complete',pin(summary),summary,flush=True)


def publish(root,p,order,data):
    phase = order['phase']
    need(read(root/'reserved.json')==order,'wrong reservation')
    rows = []
    for c in audit.cells(p,phase):
        folder = root/c['key']
        row = read(folder/'confirmed.json')
        originals(folder,c,row,data)
        rows.append(row)
    summary = audit.recount(p,phase,rows)
    need(enc(summary)==enc(read(root/'complete.json')),'wrong summary')
    raw = enc(dict(records=rows,summary=summary))+b'\n'
    write_bytes(HERE,phase+'.json.gz',gzip.compress(raw,mtime=0))
    print('verified',pin(audit.verify(p,phase)))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--dispatch',type=Path)
    mode.add_argument('--publish',type=Path)
    cli.add_argument('phase',choices=PHASES)
    opt = cli.parse_args()
    base = (opt.dispatch or opt.publish).resolve()
    p = audit.lock()
    order = audit.permit(p,opt.phase)
    need(base.is_dir() and not base.is_relative_to(f.ROOT) and enc(order)==enc(read(HERE/'release.json')) and
         not (HERE/(opt.phase+'.json.gz')).exists() and not (HERE/'tail.json.gz').exists(),'closed')
    root = base/('MOR-372-'+opt.phase+'-'+pin(p)[:12])
    data = audit.bank(base,audit.fit())
    (dispatch if opt.dispatch else publish)(root,p,order,data)


if __name__=='__main__':
    main()
