"""Ablate only the grant bit. No images, network, training, test oracle or model call."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
import multiprocessing as mp
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from read371 import HERE,a,enc,issue,lock,missing,need,pin,read,report,save,verify,verify_forced
import fit369 as env


def proposals(bank,d):
    import numpy as np
    arrays = []
    for name in ('brain','skill'):
        h = d[name]['head']
        chunk = bank[env.policy.SPAN*h:env.policy.SPAN*(h+1)]
        need(env.sha(chunk)==d[name]['commands'],'not the observed proposal')
        arrays.append(np.frombuffer(chunk,dtype='<f4').reshape(280,7))
    return arrays


@contextmanager
def heights(m,raw):
    """Observe only public robot0_eef_pos, before each applied action."""
    robot = m.env.env
    def height(packet):
        return round(float(packet['robot0_eef_pos'][2])*1e6)
    z = [height(raw)]
    step = robot.step

    def observe(u):
        before = u.tobytes()
        out = step(u)
        need(u.tobytes()==before,'mutated command')
        z.append(height(out[0]))
        return out

    robot.step = observe
    try:
        yield z
        need(len(z)==281,'incomplete proprioception')
    finally:
        robot.step = step


def commands(z,owners,brain,skill):
    active = True
    for i in range(280):
        need(len(z)==i+1,'stale proprioception')
        active = active and not env.policy.withdraw(z)
        owners.append('S' if active else 'B')
        yield (skill if active else brain)[i]


def run(folder,cell,d,bank):
    import numpy as np
    i,j,key = cell['index'],cell['role'],cell['key']
    checking = bank is None
    need(cell['source']=='missing' and key==folder.name==read(folder/'issued.spent'),'wrong scope')
    if checking:
        need(read(folder/'replay.spent')==key,'wrong replay')
        tape = np.load(folder/'applied.npy',allow_pickle=False)
        need(tape.shape==(280,7) and tape.dtype==np.float32,'bad command tape')
    else:
        brain,skill = proposals(bank,d)
    with env.scene(folder,i,j,checking) as (m,_,initial,raw),heights(m,raw) as z:
        owners = []
        sent = tape if checking else commands(z,owners,brain,skill)
        motion,applied,elapsed = env.sim.execute(m,initial,key,None,sent)
        if checking:
            saved = read(folder/'measured.json')
            need(enc(motion)==enc(saved['motion']) and saved['z']==z[:-1],'independent physical replay mismatch')
            return os.getpid(),dict(replay=pin(motion),height_replay=pin(z[:-1]),replay_ns=elapsed)
        with (folder/'applied.npy').open('xb') as out:
            np.save(out,applied,allow_pickle=False)
        return dict(key=key,z=z[:-1],owner=''.join(owners),motion=motion,wall=elapsed)


def dispatch(base):
    plan,by_id = lock()
    permit = issue(plan)
    need(enc(read(HERE/'release.json'))==enc(permit) and permit['keys'] and not (HERE/'forced.json.gz').exists()
         and base.is_absolute() and base.is_dir() and not base.is_relative_to(env.ROOT),'phase closed')
    _,bank = a.fit_data(base)
    need(a.mix(bank)==a.mixtures(),'splice bank drift')
    root = base/('MOR-371-'+pin(plan)[:12])
    root.mkdir(exist_ok=False)
    save(root/'reserved.json',permit)
    env.initialize(root)
    records = []
    with ProcessPoolExecutor(max_workers=1,mp_context=mp.get_context('spawn'),initializer=env.initialize,
                             initargs=(root,)) as verifier:
        for cell in missing(plan):
            need(not (root/'STOP').exists() and read(HERE/'release.json')==permit and
                 all(a.file_sha(HERE/k)==v for k,v in plan['sources'].items()),'halt or code/permit drift')
            d = by_id[cell['direct']]
            key = cell['key']
            folder = root/key
            folder.mkdir()
            save(folder/'issued.spent',key)
            row = run(folder,cell,d,bank)
            save(folder/'measured.json',row)
            save(folder/'replay.spent',key)
            pid,check = verifier.submit(run,folder,cell,d,None).result(timeout=180)
            need(pid!=os.getpid(),'not independent')
            row.update(check)
            ret = verify_forced(row,cell,d)
            save(folder/'confirmed.json',row)
            records.append(row)
            print('verified',len(records),cell['index'],cell['role'],ret,flush=True)
    need(lock()[0]==plan,'final drift')
    result,_ = report(plan,by_id,records)
    save(root/'complete.json',result)
    print('complete',pin(result),result['after'],flush=True)


def publish(base):
    plan,by_id = lock()
    root = base/('MOR-371-'+pin(plan)[:12])
    need(read(HERE/'release.json')==read(root/'reserved.json')==issue(plan),'wrong permit')
    rows = []
    for cell in missing(plan):
        folder = root/cell['key']
        need(read(folder/'issued.spent')==read(folder/'replay.spent')==cell['key'],'unissued control')
        rows.append(read(folder/'confirmed.json'))
    result,table = report(plan,by_id,rows)
    need(enc(result)==enc(read(root/'complete.json')),'changed report')
    a.packed(HERE/'forced.json.gz',rows)
    save(HERE/'summary.json',result)
    with (HERE/'requests.csv').open('xb') as f:
        f.write(table)
    print(pin(verify()))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument('--dispatch',type=Path)
    g.add_argument('--publish',type=Path)
    opt = p.parse_args()
    if opt.dispatch:
        dispatch(opt.dispatch.resolve())
    else:
        publish(opt.publish.resolve())
