"""Never reopen a spent trial OR replay, even if replay failed before reset."""
import argparse
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import gc
import gzip
import multiprocessing as mp
from pathlib import Path
import sys
from threading import Event

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read372 as a
import run372 as host
from read372 import HERE, enc, env, f, fault, file_sha, need, pin, read, save, sha, task, valid

PLAN = '82250249bbb4b940bae2f434b7f9f303b49728e6d07c08c8abb171ea3d963d19'
OLD = 'e3aacc791bb21df9db76c5654dd5097a44befa4ca5461d7742ac369a7775c67f'
UNKNOWN = '1cc767eabee73f377cf73b5e58b8d61590cfd90c6948ad4655b2b2fde6eb499f'
SPENT = '914eda4cc44e99f456e6d1c4fdc5a11e70c89bedb10c93846e13ed29a1e9c3a9'
STOP = HERE/'stopped.json.gz'
LATE = HERE/'remaining.json.gz'
PERMIT = HERE/'remaining-release.json'
BATCHES = ((0,1),(2,3))


def partition(p):
    need(pin(p)==PLAN,'unexpected parent')
    count = [0]*4
    before,after = [],[]
    for c in a.cells(p,'tail'):
        k = c['lane']
        count[k] += 1
        (before if count[k]<=15 else after).append(c)
    need(count==[28,28,24,24] and len(before)==60 and len(after)==44 and
         [c['key'] for c in before if c['index']==81 and c['role']==0 and c['mode']=='attenuated']==[UNKNOWN],
         'invalid stop point')
    return before,after


def incomplete(folder,c,result,data):
    key = c['key']
    need(key==UNKNOWN==read(folder/'issued.spent')==read(folder/'replay.spent') and
         not (folder/'confirmed.json').exists(),'not the missing verification')
    row = read(folder/'measured.json')
    u,v = [(folder/(n+'.bin')).read_bytes() for n in ('proposed','applied')]
    route = a.route_record(c['mode'],c['slot'],row['x_um'],result)
    need(key==row['key']==row['motion']['key'] and enc(row['route'])==enc(route) and
         sha(u)==route['proposal'] and sha(v)==route['written']==row['motion']['commands']==row['step']['sent'] and
         sha(v[:28*90])==row['step']['prefix'] and u==f.select(data,c['slot'],route['branch']) and
         fault.check(c['mode'],u,v)==route['changed'] and
         sha((folder/'task.bddl').read_bytes())==task.generate(c['index'],c['role'])[0]['bddl'],'primary drift')
    # No score, signal export, or imputed replay for this case.
    return dict(key=key,status='replay_initialization_failed',primary=pin(row),proposal=sha(u),written=sha(v))


def check_rows(subset,rows,result):
    need(type(rows) is list and len(rows)==len(subset),'incorrect ledger length')
    for cell,row in zip(subset,rows,strict=True):
        if cell['key']==UNKNOWN:
            need(set(row)=={'key','status','primary','proposal','written'} and row['key']==UNKNOWN and
                 row['status']=='replay_initialization_failed' and all(valid(row[k]) for k in
                 ('primary','proposal','written')),'changed unresolved status')
        else:
            a.score(row,cell,result)


def earlier(base,p,result,data):
    root = base/('MOR-372-tail-'+PLAN[:12])
    before,after = partition(p)
    order = read(root/'reserved.json')
    need(pin(order)==OLD==pin(a.permit(p,'tail')) and not (root/'complete.json').exists() and
         {x.name for x in root.iterdir() if x.is_dir() and not x.name.startswith('worker-')}==
         {c['key'] for c in before} and not any((root/c['key']).exists() for c in after),'wrong inventory')
    rows = []
    for c in before:
        folder = root/c['key']
        if c['key']==UNKNOWN:
            rows.append(incomplete(folder,c,result,data))
        else:
            row = read(folder/'confirmed.json')
            host.originals(folder,c,row,data)
            rows.append(row)
    need(pin(rows)==SPENT,'stopped ledger drift')
    check_rows(before,rows,result)
    return rows


def batch(rows,subset):
    return [rows[c['key']] for c in subset]


def order_for(p,result):
    before,after = partition(p)
    rows = read(STOP)
    need(pin(rows)==SPENT,'stopped ledger drift')
    check_rows(before,rows,result)
    need(pin(a.permit(p,'tail'))==OLD,'stale pilot')
    return dict(plan=PLAN,spent=pin(rows),old=OLD,source=file_sha(Path(__file__)),
                keys=[c['key'] for c in after],batches=[list(t) for t in BATCHES])


def complete(p,result,late):
    before,after = partition(p)
    early = read(STOP)
    need(pin(early)==SPENT,'stopped ledger drift')
    check_rows(before,early,result)
    check_rows(after,late,result)
    rows = {r['key']:r for r in early+late}
    need(len(rows)==104,'not a partition')
    return batch(rows,a.cells(p,'tail'))


def check_group(rows):
    if UNKNOWN not in {r['key'] for r in rows}:
        a.paired(rows)
        return
    c,m,bad,b = rows
    need(bad['key']==UNKNOWN and m['route']['proposal']==b['route']['proposal'] and
         c['route']['proposal']==bad['proposal'] and len({r['x_um'] for r in (c,m,b)})==1 and
         all(m['step'][k]==b['step'][k] for k in ('prefix','states90')) and
         m['motion']['signals'][:90]==b['motion']['signals'][:90],'unmatched surviving pair')


def verify(p,result):
    need(pin(a.permit(p,'tail'))==OLD,'pilot changed')
    rows = complete(p,result,read(LATE))
    for i in range(0,len(rows),4):
        check_group(rows[i:i+4])
    return rows


def process(folder,c,trained):
    try:
        return host.run(folder,c,trained)
    finally:
        gc.collect()


def lane(root,p,order,lane_id,result,data,stop):
    before,after = partition(p)
    seen = {r['key']:r for r in read(STOP)}
    group = [seen[c['key']] for c in before if c['lane']==lane_id][-3:]
    cfg = dict(max_workers=1,mp_context=mp.get_context('spawn'),initializer=env.initialize,initargs=(root,))
    with ProcessPoolExecutor(**cfg) as primary, ProcessPoolExecutor(**cfg) as verifier, host.halt_others(stop):
        for c in after:
            if c['lane']!=lane_id:
                continue
            key = c['key']
            need(not stop.is_set() and not (root/'STOP').exists() and not (HERE/'release.json').exists() and
                 key not in seen and key in order['keys'] and enc(read(PERMIT))==enc(order) and
                 file_sha(Path(__file__))==order['source'] and
                 all(file_sha(HERE/k)==v for k,v in p['sources'].items()) and
                 all(file_sha(f.ROOT/k)==v for k,v in read(HERE/'scope.json')['sources'].items()),'halt or drift')
            folder = root/key
            folder.mkdir()
            save(folder/'issued.spent',key)
            pid,row = primary.submit(process,folder,c,(data,result['means'])).result(timeout=240)
            save(folder/'measured.json',row)
            need(enc(row['route'])==enc(a.route_record(c['mode'],c['slot'],row['x_um'],result)),'wrong control')
            save(folder/'replay.spent',key)
            other,check = verifier.submit(process,folder,c,None).result(timeout=240)
            need(pid!=other,'not independent')
            row.update(check)
            a.score(row,c,result)
            save(folder/'confirmed.json',row)
            host.originals(folder,c,row,data)
            group.append(row)
            if len(group)==4:
                check_group(group)
                group.clear()
            print('confirmed new',lane_id,c['index'],c['role'],c['mode'],flush=True)
    need(not group,'incomplete lane')


def collect(root,p,result,data):
    rows = []
    for c in partition(p)[1]:
        folder = root/c['key']
        row = read(folder/'confirmed.json')
        host.originals(folder,c,row,data)
        rows.append(row)
    complete(p,result,rows)
    return rows


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('stage',choices=('seal-stop','release','dispatch','publish','verify'))
    cli.add_argument('base',nargs='?',type=Path)
    args = cli.parse_args()
    p,result = a.lock(),a.fit()
    if args.stage=='verify':
        print('tail with one unverified replay:',pin(verify(p,result)))
        return
    base = args.base.resolve()
    need(base.is_dir() and not base.is_relative_to(f.ROOT) and not (HERE/'release.json').exists() and
         not (HERE/'tail.json.gz').exists() and not LATE.exists(),'closed')
    data = a.bank(base,result)
    old = earlier(base,p,result,data)
    if args.stage=='seal-stop':
        host.write_bytes(HERE,STOP.name,gzip.compress(enc(old)+b'\n',mtime=0))
        print('closed',pin(old),len(old),'unverified',UNKNOWN)
        return
    order = order_for(p,result)
    need(pin(old)==order['spent'],'changed private record')
    root = base/('MOR-372-remaining-'+PLAN[:12])
    if args.stage=='release':
        need(not root.exists(),'already issued')
        save(PERMIT,order)
        print('order',pin(order),len(order['keys']))
        return
    need(pin(read(PERMIT))==pin(order),'not permitted')
    if args.stage=='dispatch':
        root.mkdir(exist_ok=False)
        save(root/'reserved.json',order)
        stop = Event()
        for ids in BATCHES:
            with ThreadPoolExecutor(max_workers=2) as pool:
                jobs = [pool.submit(lane,root,p,order,k,result,data,stop) for k in ids]
                for job in jobs:
                    job.result()
        rows = collect(root,p,result,data)
        need(p==a.lock() and pin(read(PERMIT))==pin(order),'source or permission drift')
        save(root/'complete.json',pin(rows))
        print('sealed',pin(rows),len(rows))
    else:
        rows = collect(root,p,result,data)
        need(pin(read(root/'reserved.json'))==pin(order) and read(root/'complete.json')==pin(rows),'not sealed')
        host.write_bytes(HERE,LATE.name,gzip.compress(enc(rows)+b'\n',mtime=0))
        print('tail with one unverified replay:',pin(verify(p,result)))


if __name__=='__main__':
    main()
