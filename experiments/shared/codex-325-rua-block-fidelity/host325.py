"""Organizer-only paired replay. No policy, online servo replanning, rendering or action export."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import gc
import multiprocessing as mp
import os
from pathlib import Path
import sys
import traceback
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit325 as audit
from audit325 import need, pin, score, read, study
import run319 as old
from run319 import sha, save, encode


def original(bank,i):
    row = audit.originals()[i]
    t,d = row['ticket'],row['physical']
    src = bank/t['key']
    need(src.resolve(strict=True)==src and pin(read(src/'receipt.json'))==pin(row),'wrong control')
    a = np.load(src/'actions.npy',allow_pickle=False)
    need(old.crossed.modes(t,a)==d['modes'] and [sha(a[:n].tobytes()) for n in score.ENDS]==d['commands'],
         'different motion requests')
    return a


def project(u,mode,code,i):
    sent,errors = study.transmit(u,mode,code)
    # Independent elementwise implementation, including ties-to-even and signed-zero transport.
    for k,flag in enumerate(code,1):
        part = slice(280*k,280*(k+1))
        ref = u[part].copy()
        if flag=='1':
            scale = 127 if mode=='q127' else 7
            ref[:,:6] = [[round(float(v)*scale)/scale for v in row[:6]] for row in ref]
        need(ref.tobytes()==sent[part].tobytes(),'motion mapping mismatch')
    doc = dict(mode=mode,code=code,index=i,commands=[sha(sent[:n].tobytes()) for n in score.ENDS],error=errors)
    return doc,sent


def prepare(source,bank):
    need(source.resolve(strict=True)==source and bank.resolve(strict=True)==bank and bank.name=='trials' and
         bank.parent!=source.parent and not any((p.parent/'STOP').exists() for p in (source,bank)),
         'ambiguous or stopped input')
    old.source_check(source,'pilot',old.PILOT)
    need(old.collect(bank,source,old.grant('pilot',old.PILOT))==audit.SOURCE==read(bank/'pilot'/'complete.json'),
         'wrong control archive')
    raw = [original(bank,i) for i in range(32)]
    items = [project(raw[i],mode,code,i)[0] for mode,code,i in audit.conditions()]
    return audit.schedule(items)[0]


def request(bank,job,a):
    i = job['index']
    doc,sent = project(original(bank,i),a['mode'],a['code'],i)
    need(pin(doc)==pin(a)==job['assignment'] and audit.identity(i,a['commands'])==job['key'],
         'changed scheduled transport')
    return sent


def active(root,source,bank):
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and 'torch' not in sys.modules and
         not any((p/'STOP').exists() for p in (root,root.parent,source.parent,bank.parent)),'unsafe or stopped')


def execute(payload):
    root,source,bank,job,a,replay = payload
    active(root,source,bank)
    need(os.environ.get('LIBERO_CONFIG_PATH')==str(root/'config'),'different runtime')
    dst = root/job['key']
    t = audit.originals()[job['index']]['ticket']
    if replay:
        need(read(dst/'issued.json')==job,'missing job')
        save(dst/'replay.lock',job)
    else:
        dst.mkdir()
        save(dst/'issued.json',job)
    env = None
    try:
        j,src,previous,prefix,trace = old.evidence(source,t)
        sent = request(bank,job,a)
        if replay:
            tape = np.load(dst/'applied.npy',allow_pickle=False)
            need(tape.tobytes()==sent.tobytes(),'applied command changed')
        else:
            tape = sent
        env,scene = old.control.handover(j,src,True)
        d,u,elapsed = old.crossed.episode(env,scene,t,prefix,tape)
        need(u.tobytes()==sent.tobytes() and d['states'][0]==trace and d['commands']==a['commands'],
             'prefix or delivered commands differ')
        if not replay:
            with (dst/'applied.npy').open('xb') as f:
                np.save(f,u,allow_pickle=False)
            save(dst/'primary.json',dict(physical=d,elapsed_ns=elapsed))
            return job['key']
        primary = read(dst/'primary.json')
        need(encode(d)==encode(primary['physical']),'independent playback differed')
        row = dict(primary,ticket=t,replay=pin(d))
        score.verify(t,row,old.card.names(j['scene']),previous)
        receipt = dict(job=job,result=row)
        save(dst/'receipt.json',receipt)
        return receipt
    except BaseException:
        with (dst/'error.txt').open('x',encoding='utf8') as f:
            f.write(traceback.format_exc())
        raise
    finally:
        if env is not None:
            env.close()
        gc.collect()


def collect(root,source,bank,plan):
    active(root,source,bank)
    need(pin(plan)==read(root/'spent.json')==pin(read(root/'plan.json')) and
         len(list(root.glob('*/issued.json')))==len(plan['jobs']) and not list(root.glob('*/error.txt')),
         'unidentified or failed trial')
    rows = read(root/'receipts.json')
    assignments = {pin(a):a for a in plan['assignments']}
    for job,r in zip(plan['jobs'],rows,strict=True):
        dst = root/job['key']
        primary = {k:r['result'][k] for k in ('physical','elapsed_ns')}
        need(dst.resolve(strict=True)==dst and job==read(dst/'issued.json')==read(dst/'replay.lock') and
             pin(read(dst/'primary.json'))==pin(primary) and pin(r)==pin(read(dst/'receipt.json')),
             'different grant or replay')
        tape = np.load(dst/'applied.npy',allow_pickle=False)
        need(tape.shape==(840,7) and tape.dtype==np.dtype('<f4') and
             request(bank,job,assignments[job['assignment']]).tobytes()==tape.tobytes(),'different applied bytes')
    return audit.check(plan,rows)


def run(root,source,bank,plan,permit):
    active(root,source,bank)
    need(root.resolve()==root and not root.exists() and not root.is_symlink() and root.parent.is_dir() and
         root.parent not in (source.parent,bank.parent) and permit==pin(plan),'new output and exact digest required')
    root.mkdir(mode=0o700)
    save(root/'spent.json',permit)
    save(root/'plan.json',plan)
    need(old.control.cpu.g.configure(root)==old.control.cpu.g.prior()['stack'],'changed engine')
    items = {pin(a):a for a in plan['assignments']}
    jobs,n = plan['jobs'],plan['workers']
    for replay in (False,True):
        rows = []
        with ProcessPoolExecutor(max_workers=n,mp_context=mp.get_context('spawn')) as pool:
            for start in range(0,len(jobs),n):
                active(root,source,bank)
                batch = [(root,source,bank,j,items[j['assignment']],replay) for j in jobs[start:start+n]]
                rows.extend(pool.map(execute,batch))
                print('REPLAY' if replay else 'PRIMARY',len(rows),flush=True)
        if not replay:
            need(rows==[job['key'] for job in jobs],'wrong application order')
    save(root/'receipts.json',rows)
    report = collect(root,source,bank,plan)
    need(report['ledger']==pin(rows),'different ledger')
    save(root/'complete.json',pin(report))
    print('SEALED',len(jobs),pin(rows),pin(report),flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=['plan','run'])
    p.add_argument('--source',required=True,type=Path,help='trusted 318 trials directory')
    p.add_argument('--bank',required=True,type=Path,help='trusted 319 trials directory')
    p.add_argument('--out',type=Path)
    p.add_argument('--permit')
    args = p.parse_args()
    old.preflight()
    planned = prepare(args.source,args.bank)
    if args.mode=='plan':
        need(args.out is None and args.permit is None,'read-only stage')
        print(encode(planned).decode())
    else:
        run(args.out,args.source,args.bank,planned,args.permit)
