"""Only the three remaining pilot pairs, after verifying both first-pair receipts in place."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import run310 as r
from run310 import audit, locked, need, pin, read, save

FIRST = '5b4101eb181138241e68f5cf8eaf49249cd9192cb540d0934f90de349a3cce66'
PART = 'pilot_tail'


def predecessor(root):
    rows = {}
    for name in r.BLOCKS:
        work = root/name
        need(work.is_dir() and work.resolve()==work and (HERE/f'spent-first-{name}').is_dir(),
             'missing original working directory')
        expected = r.assignment(name)
        need(pin(read(work/'assigned.json'))==pin(expected)==pin(read(HERE/f'grant-first-{name}.json')) and
             pin(read(work/'synthetic.json'))==locked()['profiles'][name]['profile'],
             'different first permit or worker')
        items = [r.inspect(work,name,t['index']) for t in expected['tickets']]
        need(pin(items)==pin(read(work/'receipts.json'))==read(work/'complete.json'),'first receipts changed')
        rows[name] = items
    need(pin(rows)==FIRST and audit.paired('first',rows)['ledger']==FIRST,'unverified first pair')
    return FIRST


def assignment(name):
    need(name in r.BLOCKS and locked()['parts'][PART]==[2,8],'different pilot')
    todo = [audit.tag(name,i) for i in range(2,8)]
    old = {t['key'] for m in r.BLOCKS for t in r.assignment(m)['tickets']}
    need(len(old)==4 and len({t['key'] for t in todo}-old)==6,'repeated pilot identity')
    return dict(policy=name,roster=r.PLAN,hardware=r.DEVICE,audit=audit.EVENTS,part=PART,
                previous=FIRST,tickets=todo)


def absent(path):
    return not path.exists() and not path.is_symlink()


def authorize(root,name,release):
    grant = assignment(name)
    need(audit.digest(release) and release==pin(grant)==pin(read(HERE/f'grant-tail-{name}.json')),
         'not a three-pair release')
    need(absent(HERE/f'spent-tail-{name}') and absent(HERE/'pilot_tail.json.gz') and
         absent(root/name/PART) and all(absent(root/name/t['key']) for t in grant['tickets']),
         'attempt already known or uncertain')
    need(predecessor(root)==grant['previous'],'different parent')
    return grant


def run(args):
    root,name = args.run.resolve(strict=True),args.policy
    permit = authorize(root,name,args.release)
    need(r.native.hardware(args.gpu)==r.DEVICE,'different device')
    (HERE/f'spent-tail-{name}').mkdir(mode=0o700)
    work = root/name/PART
    work.mkdir(mode=0o700)
    save(work/'assigned.json',permit)
    profile = locked()['profiles'][name]
    need(r.native.g.configure(work)==r.native.g.prior()['stack'] and
         r.native.g.p.verify_assets()==r.native.first.ASSETS,'asset or stack drift')
    entry,probe = ((r.native.gate.ENTRY,r.native.gate.profile) if name=='molmo' else
                   (r.native.base.gate.NATIVE.entry,r.native.second.profile))
    with r.exclusive_device(args.gpu) as egl, r.sim.policy_worker(entry,args.worker_python,args.dependencies) as client:
        test = probe(client,args.gpu)
        save(work/'synthetic.json',test)
        need(pin(test)==profile['profile'] and client.spec['native_replan_horizon']==profile['horizon'],
             'changed policy response')
        # Same per-policy key directory and exactly the same execution/isolated replay as the first pair.
        items = [r.issue(root/name,name,t['index'],client,egl,args.gpu) for t in permit['tickets']]
    save(work/'receipts.json',items)
    save(work/'complete.json',pin(items))
    print('SEALED',name,PART,len(items),pin(items),flush=True)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--run',required=True,type=Path)
    cli.add_argument('--policy',choices=r.BLOCKS,required=True)
    cli.add_argument('--gpu',type=int,required=True)
    cli.add_argument('--worker-python',type=Path,required=True)
    cli.add_argument('--dependencies',required=True)
    cli.add_argument('--release',required=True)
    run(cli.parse_args())
