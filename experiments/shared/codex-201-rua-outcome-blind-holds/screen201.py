"""Admission for a second renderer. Reproduce one previously recorded boundary per workspace, not its HOLD."""
import argparse
import gc
from pathlib import Path
import subprocess

import resume201 as prior
from resume201 import p, read, save, encode, sha, need, run

SHARD = 'a4133088b728995865b1ad3c79e68e40982adb8259fdc9ae2d6a816c592f6c61'


def references():
    rows = { -1:read(p.HERE/'pilot.json'),0:prior.part(p.HERE/'shard0.json.gz') }
    need(p.locked()[1]==run.PLAN and sha(encode(rows[-1]))==prior.PILOT and sha(encode(rows[0]))==SHARD,
         'different gate population')
    refs = {}
    for s,docs in rows.items():
        for i,d in zip(p.slots(s),docs,strict=True):
            p.check(i,d)
            room = p.anchor(i)['room']
            if room not in refs or i<refs[room]['slot']:
                refs[room] = dict(slot=i,room=room,**{k:d[k] for k in ('prefix','rgb','first_input')})
    need(set(refs)==set(p.ROOMS),'missing workspace')
    return [refs[k] for k in p.ROOMS]


def device(gpu):
    rows = subprocess.check_output(['nvidia-smi','-i',str(gpu),'--query-gpu=name,driver_version',
                                    '--format=csv,noheader'],text=True,timeout=15).strip().splitlines()
    need(len(rows)==1 and len(rows[0].split(', '))==2,'unresolved hardware')
    return sha(encode(rows[0].split(', ')))


def audit(doc):
    need(set(doc)=={'hardware','verified','roster','stack','assets','new_suffixes','new_queries'} and
         doc['hardware']==HARDWARE and doc['roster']==run.PLAN and doc['stack']==run.prior()['stack'] and
         doc['assets']==124 and doc['new_suffixes']==doc['new_queries']==0 and
         encode(doc['verified'])==encode(references()),'not an equivalent boundary replay')
    return sha(encode(doc))


def main(args):
    work = args.work.resolve()
    roots = {k:getattr(args,k).resolve(strict=True) for k in p.POLICIES}
    need(all(not work.is_relative_to(d) and not d.is_relative_to(work) for d in roots.values()),'overlap')
    specs = references()
    need(device(args.gpu)==HARDWARE,'different GPU family or driver')
    work.mkdir()
    stack,assets = run.configure(work),run.verify_assets()
    need(stack==run.prior()['stack'] and assets==124,'different simulation stack')
    observed = []
    with run.runner.base.sim.exclusive_device(args.gpu) as egl:
        for spec in specs:
            i = spec['slot']
            t,h,m = p.task(i)
            tape = run.history(roots[m['source']],i)
            need(run.images.exclusive(args.gpu),'shared device')
            path = work/str(i)
            path.mkdir()
            env = run.admission.handover(t,path,egl,h)
            try:
                raw = run.observe_prefix(env,t,m,tape,path)
            finally:
                env.close()
                del env
                gc.collect()
            received = dict(raw,slot=i,room=m['room'])
            run.images.images((path/'pair.rgb').read_bytes(),received)
            save(path/'observed.json',received)
            need(run.images.exclusive(args.gpu) and encode(received)==encode(spec),'shared device or different input')
            observed.append(received)
            print('MATCH',i,sha(encode(received)),flush=True)
    result = dict(hardware=device(args.gpu),roster=run.PLAN,verified=observed,stack=stack,assets=assets,
                  new_suffixes=0,new_queries=0)
    pin = audit(result)
    save(work/'screen.json',result)
    print(pin)


HARDWARE = '6671380cb748a91ec002586db35bbf89da98450c7700837bee822475287d685d'

if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('work',*p.POLICIES):
        parser.add_argument('--'+key,required=True,type=Path)
    parser.add_argument('--gpu',required=True,type=int)
    main(parser.parse_args())
