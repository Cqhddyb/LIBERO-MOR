"""Batch adapter for the fresh-camera host. CPU prefix rebuild -> live worker -> independent replay."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
import multiprocessing as mp
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_fresh as app
from vla_diag_rua_fresh import h,need,pin,wire,v1
import vla_diag_rua_named_skills as skill


def order(panel, anchor, worker, deployment, prior):
    need(panel in ('dev','transfer') and all(h.valid(d) for d in (anchor,worker,deployment,prior)),
         'unbound participant or previous release')
    sources = {p.name:skill.sha(p.read_bytes().replace(b'\r\n',b'\n')) for p in (Path(__file__),Path(skill.__file__))}
    identity = dict(schema=skill.SCHEMA,anchor=anchor,worker=worker,deployment=deployment,host=sources)
    plan = app.upgrade(v1.make_plan(panel,pin(identity),worker))
    return dict(plan=plan,peer=identity,prior=prior,workers=4 if panel=='dev' else 8)


def batches(ids, width):
    need(type(width) is int and width>0 and ids and ids==sorted(set(ids)),'bad schedule')
    for start in range(0,len(ids),width):
        yield ids[start:start+width]


def run(root, permit, prepare, peer):
    import host305 as cpu
    old, r = cpu.old, cpu.r
    need(root.resolve()==root and os.environ.get('CUDA_VISIBLE_DEVICES')=='' and
         os.getenv('GALLIUM_DRIVER')=='llvmpipe' and os.getenv('LIBGL_ALWAYS_SOFTWARE')=='1' and
         os.getenv('MUJOCO_GL')=='egl' and not os.environ.get('MUJOCO_EGL_DEVICE_ID') and
         not {'mujoco','torch','libero'}&set(sys.modules),'require isolated software host')
    auth = v1.read(root.with_suffix('.permit'))
    cred = auth['peer']
    need(pin(auth)==permit==pin(order(root.name,cred['anchor'],cred['worker'],cred['deployment'],auth['prior'])),
         'invalid order')
    plan = auth['plan']
    roster = old.ph.roster()
    need(pin(roster)==plan['roster'],'wrong inputs')
    ctx = mp.get_context('spawn')
    n = auth['workers']
    ids = plan['ids']

    def pool():
        return ProcessPoolExecutor(max_workers=n,mp_context=ctx,initializer=r.frames.swap.old.initialize)

    if prepare:
        need(peer is None,'no worker during prefix rebuild')
        root.mkdir()
        wire.save(root/'plan.json',plan)
        need(r.cpu.g.configure(root)==r.cpu.g.prior()['stack'],'physics stack drift')
        (root/'rebuilt').mkdir()
        with pool() as builder:
            for batch in batches(ids[::2],n):
                tasks = [builder.submit(old.rebuild,root/'rebuilt'/str(i//2),i) for i in batch]
                for i,t in zip(batch,tasks,strict=True):
                    need(t.result()==roster[i]['prefix']==roster[i+1]['prefix'],'regenerated prefix drift')
                print('PREFIX',batch[-1],flush=True)
        wire.save(root/'prepared.json',permit)
        return

    need(peer is not None and peer.is_absolute() and peer.resolve(strict=True)==peer and peer.is_file() and
         v1.read(root/'prepared.json')==permit and pin(v1.read(root/'plan.json'))==pin(plan) and
         (root/'config/config.yaml').read_bytes()==b'{}\n','unprepared run or untrusted peer')
    os.environ['LIBERO_CONFIG_PATH'] = str(root/'config')
    wire.save(root/'spent.json',permit)
    (root/'trials').mkdir()
    seen, trace = set(), []
    with wire.worker([str(peer)],plan['timeout_s']) as ask, (root/'routes.jsonl').open('xb') as log:
        hello = wire.encode(dict(gate=cred['anchor']))+b'\n'
        need(ask(hello)==hello,'peer changed before delivery')

        def deliver(i,packet):
            reply,receipt = skill.bridge(packet,ask)
            event = dict(receipt,index=i)
            trace.append(event)
            log.write(wire.encode(event)+b'\n')
            log.flush()
            return reply

        with pool() as live:
            for batch in batches(ids,n):
                with ExitStack() as stack:
                    pending,tasks = {},[]
                    for i in batch:
                        reader,sender = ctx.Pipe()
                        pending[stack.enter_context(reader)] = i
                        tasks.append(live.submit(cpu.live,root,plan,i,stack.enter_context(sender)))
                    cpu.host.bridge(pending,deliver,seen)
                    need([t.result() for t in tasks]==batch,'wrong participant indices')
                print('PRIMARY',batch[-1],len(trace),flush=True)
    wire.save(root/'routed.json',dict(permit=permit,routes=pin(trace)))
    rows = []
    with pool() as judge:
        for batch in batches(ids,n):
            tasks = [judge.submit(old.trial,root,plan,i,None) for i in batch]
            for i,t in zip(batch,tasks,strict=True):
                row = t.result()
                need(row['index']==i,'replay order changed')
                cpu.verify_camera(row)
                rows.append(row)
            print('REPLAY',batch[-1],flush=True)
    need(len(trace)==len(seen)==sum(len(row['receipt']['decisions']) for row in rows),'question count changed')
    skill.handbacks(rows)
    wire.save(root/'ledger.json',dict(plan=plan,records=rows,digest=pin(rows)))
    print('SEALED',len(rows),pin(rows),pin(trace),flush=True)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('mode',choices=('prepare','live'))
    cli.add_argument('root',type=Path)
    cli.add_argument('permit')
    cli.add_argument('--peer',type=Path)
    args = cli.parse_args()
    run(args.root,args.permit,args.mode=='prepare',args.peer)
