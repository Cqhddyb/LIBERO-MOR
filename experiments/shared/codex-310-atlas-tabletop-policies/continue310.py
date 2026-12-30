"""One registered 80-request block. Cannot infer permission for the following block."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import blocks310 as blocks
import pilot310 as pilot
from pilot310 import r, read, pin, save, need, absent


def read_records(root,name,part,permit,ids):
    folder = root/name
    work = folder/part
    label = 'tail' if part=='pilot_tail' else part
    need(work.is_dir() and work.resolve()==work and (HERE/f'spent-{label}-{name}').is_dir(),
         'missing or aliased predecessor')
    need(pin(read(work/'assigned.json'))==pin(permit)==pin(read(HERE/f'grant-{label}-{name}.json')) and
         pin(read(work/'synthetic.json'))==r.locked()['profiles'][name]['profile'], 'different grant or profile')
    records = [r.inspect(folder,name,i) for i in ids]
    need(pin(records)==pin(read(work/'receipts.json'))==read(work/'complete.json'),'unsealed predecessor')
    return records


def predecessors(root,number):
    blocks.indices(number)
    need(pilot.predecessor(root)==blocks.PILOT['first'],'changed first pair')
    data = {m:read_records(root,m,'pilot_tail',pilot.assignment(m),range(2,8)) for m in r.BLOCKS}
    need(r.audit.paired('pilot_tail',data)['ledger']==blocks.PILOT['pilot_tail'],'changed pilot tail')
    pins = []
    for k in range(number):
        batch = {m:read_records(root,m,f'group{k}',blocks.assignment(m,k,pins),blocks.indices(k)) for m in r.BLOCKS}
        pins.append(blocks.paired(k,batch,pins)['ledger'])
    return pins


def authorize(root,name,number,release):
    ids = blocks.indices(number)
    need(name in r.BLOCKS and r.audit.digest(release),'invalid policy or digest')
    work = root/name
    need(work.is_dir() and work.resolve()==work,'unknown parent directory')
    for j in range(number,len(blocks.SPANS)):
        need(all(absent(p) for p in (HERE/f'spent-group{j}-{name}',work/f'group{j}',HERE/f'group{j}.json.gz')),
             'batch already known or uncertain')
    need(all(absent(work/r.audit.tag(name,i)['key']) for i in range(ids.start,328)),'attempt already known')
    permit = blocks.assignment(name,number,predecessors(root,number))
    need(pin(permit)==release==pin(read(HERE/f'grant-group{number}-{name}.json')),'not the registered release')
    return permit


def run(args):
    root,name,k = args.run.resolve(strict=True),args.policy,args.block
    permit = authorize(root,name,k,args.release)
    need(r.native.hardware(args.gpu)==r.DEVICE,'different device')
    part = f'group{k}'
    (HERE/f'spent-{part}-{name}').mkdir(mode=0o700)
    work = root/name/part
    work.mkdir(mode=0o700)
    save(work/'assigned.json',permit)
    profile = r.locked()['profiles'][name]
    need(r.native.g.configure(work)==r.native.g.prior()['stack'] and
         r.native.g.p.verify_assets()==r.native.first.ASSETS,'asset or stack drift')
    entry,probe = ((r.native.gate.ENTRY,r.native.gate.profile) if name=='molmo' else
                   (r.native.base.gate.NATIVE.entry,r.native.second.profile))
    items = []
    with r.exclusive_device(args.gpu) as egl, r.sim.policy_worker(entry,args.worker_python,args.dependencies) as client:
        test = probe(client,args.gpu)
        save(work/'synthetic.json',test)
        need(pin(test)==profile['profile'] and client.spec['native_replan_horizon']==profile['horizon'],
             'changed policy response')
        for i in blocks.indices(k):
            need(absent(root/'STOP') and absent(root/name/'STOP'),'stop requested')
            items.append(r.issue(root/name,name,i,client,egl,args.gpu))
    need(pin([v['ticket'] for v in items])==permit['tickets_sha256'],'incomplete block')
    save(work/'receipts.json',items)
    save(work/'complete.json',pin(items))
    print('SEALED',name,part,len(items),pin(items),flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',required=True,type=Path)
    parser.add_argument('--policy',choices=r.BLOCKS,required=True)
    parser.add_argument('--block',choices=range(len(blocks.SPANS)),type=int,required=True)
    parser.add_argument('--gpu',type=int,required=True)
    parser.add_argument('--worker-python',required=True)
    parser.add_argument('--dependencies',required=True)
    parser.add_argument('--release',required=True)
    run(parser.parse_args())
