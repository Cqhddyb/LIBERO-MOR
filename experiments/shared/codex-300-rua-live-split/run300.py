"""One-attempt, isolated CPU simulations. The parent relays anonymous JSONL to an external worker."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
import gc
import multiprocessing as mp
from multiprocessing.connection import wait
import os
from pathlib import Path
import sys
import traceback
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import physical300 as ph
from physical300 import h,api,p,r,need,pin,wire


def schedule(phase,anchor=None,prior=None):
    need(phase in ('control','dev','transfer'),'unknown phase')
    mock = phase=='control'
    need((mock and anchor is prior is None) or (not mock and h.valid(anchor) and h.valid(prior)),
         'unverified predecessor')
    return dict(schema=api.VERSION,phase=phase,profile=p.CONTROL if mock else p.PEER,anchor=anchor,
                prior=prior,roster=ph.ROSTER,workers=4 if phase!='transfer' else 8,
                ids=list(range(16,600) if phase=='transfer' else range(16)))


def relay(pipe):
    def ask(packet):
        pipe.send_bytes(packet)
        need(pipe.poll(150),'reply expired; no retry')
        return pipe.recv_bytes(4096)
    return ask


def execute(root,source,i,profile,pipe):
    folder = root/str(i)
    if pipe is not None:
        folder.mkdir()
    env = None
    try:
        need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and 'torch' not in sys.modules and
             os.environ.get('LIBERO_CONFIG_PATH')==str(root/'config'),'unsafe process')
        q,t,j,src,prefix = ph.job(source,i)
        ticket = dict(profile=profile,question=pin(q))
        if pipe is not None:
            r.save(folder/'start.json',ticket)
        else:
            need(r.read(folder/'start.json')==ticket,'incorrect replay ticket')
            r.save(folder/'replay.lock',ticket)
        started = h.clock()
        env,scene = r.original.handover(j,src,True)
        s = r.original.vocabulary(scene,j['goal'])
        if pipe is not None:
            sim = ph.Sim(env,s,prefix,q,profile)
            reset = h.clock()-started
            row = api.run(folder,sim.registration,sim,relay(pipe))
            elapsed = h.clock()-started
            tape,proof = sim.finish(row)
            with (folder/'actions.npy').open('xb') as f:
                np.save(f,tape,allow_pickle=False)
            r.save(folder/'primary.json',dict(index=i,registration=sim.registration,receipt=row,
                   reset_ns=reset,elapsed_ns=elapsed,physical=pin(proof)))
            r.save(folder/'proof.json',proof)
            pipe.send_bytes(b'')
            return i
        doc = r.read(folder/'primary.json')
        proof = r.read(folder/'proof.json')
        need(pin(proof)==doc['physical'],'altered proof')
        tape = np.load(folder/'actions.npy',allow_pickle=False)
        checked = ph.replay(env,s,t,prefix,tape,doc['registration'],doc['receipt'],proof)
        row = dict(doc,replay=checked)
        r.save(folder/'verified.json',row)
        return row
    except BaseException:
        with (folder/'error.txt').open('x',encoding='utf8') as f:
            f.write(traceback.format_exc())
        if pipe is not None:
            pipe.send_bytes(b'failed')
        raise
    finally:
        if pipe is not None:
            pipe.close()
        if env is not None:
            env.close()
        del env
        gc.collect()


def bridge(connections,ask,seen):
    pending = {conn:(i,0) for i,conn in connections.items()}
    while pending:
        ready = wait(list(pending),timeout=240)
        need(ready,'no simulator response; do not retry')
        for conn in ready:
            i,n = pending[conn]
            packet = conn.recv_bytes(530000)
            if not packet:
                need(n in (1,2),'no decision')
                del pending[conn]
                continue
            need(n<2 and packet.startswith(b'{"rgb":') and packet.endswith(b'\n') and
                 (i,n) not in seen,'failed, malformed or duplicate session-field')
            seen.add((i,n))
            pending[conn] = i,n+1
            conn.send_bytes(ask(i,packet))


def worker(stack,order,peer):
    if order['phase']=='control':
        need(peer is None,'unexpected peer')
        peers = [stack.enter_context(wire.worker([sys.executable,'-B','-I','-S',str(HERE/'control300.py'),
                                                  format(k,'02b')],30)) for k in range(4)]
        return lambda i,packet:peers[i//4](packet)
    need(peer.is_absolute() and peer.resolve(strict=True)==peer and peer.is_file(),'invalid worker')
    channel = stack.enter_context(wire.worker([str(peer)],120))
    hello = wire.encode(dict(gate=order['anchor']))+b'\n'
    need(channel(hello)==hello,'peer gate failed before dispatch')
    return lambda i,packet:channel(packet)


def pool_run(root,source,order,peer,replay):
    n,ids = order['workers'],order['ids']
    seen,results = set(),[]
    ctx = mp.get_context('spawn')
    with ExitStack() as stack:
        ask = None if replay else worker(stack,order,peer)
        with ProcessPoolExecutor(max_workers=n,mp_context=ctx,initializer=r.frames.swap.old.initialize) as pool:
            for start in range(0,len(ids),n):
                batch = ids[start:start+n]
                with ExitStack() as pipes:
                    tasks,connections = [],{}
                    for i in batch:
                        out = None
                        if not replay:
                            here,out = ctx.Pipe()
                            connections[i] = pipes.enter_context(here)
                            pipes.enter_context(out)
                        tasks.append(pool.submit(execute,root,source,i,order['profile'],out))
                    if not replay:
                        bridge(connections,ask,seen)
                    results.extend(t.result(timeout=240) for t in tasks)
                print('REPLAY' if replay else 'PRIMARY',len(results),flush=True)
    if not replay:
        need(results==ids,'wrong indices')
    return results


def collect(root,order,source):
    rows = r.read(root/'records.json')
    need(pin(order)==pin(r.read(root/'grant.json'))==pin(r.read(root.parent/(order['phase']+'.permit')))
         and pin(rows)==r.read(root/'complete.json'),'changed order or result')
    for row,i in zip(rows,order['ids'],strict=True):
        q,t,j,src,prefix = ph.job(source,i)
        d = root/str(i)
        receipt = row['receipt']
        private = d/receipt['session']
        proof = r.read(d/'proof.json')
        tape = np.load(d/'actions.npy',allow_pickle=False)
        p.verify(q,order['profile'],row)
        need(not (d/'error.txt').exists() and pin(row)==pin(r.read(d/'verified.json')) and
             pin(row)==pin(dict(r.read(d/'primary.json'),replay=row['replay'])) and
             r.read(d/'start.json')==r.read(d/'replay.lock')==dict(profile=order['profile'],question=pin(q)) and
             r.read(private/'started.json')==dict(schema=api.VERSION,registration=pin(row['registration'])) and
             pin(receipt)==pin(r.read(private/'sealed.json')) and pin(proof)==row['physical'] and
             tape[:280].tobytes()==prefix.tobytes() and len(tape)==row['replay']['ticks'] and
             [h.sha(tape[:k].tobytes()) for k in range(280,len(tape)+1,280)]==proof['commands'] and
             proof['ends']==[v['end']['state'] for v in receipt['returns']],'evidence drift')
        for k,v in enumerate(receipt['returns']):
            grant = r.read(private/f'grant{k}.json')
            need(pin(r.read(private/f'return{k}.json'))==pin(v) and grant.pop('token')==v['grant']==pin(grant),
                 'grant drift')
        for decision in receipt['decisions']:
            issued = r.read(private/(decision['field']+'.issued'))
            need(pin(r.read(private/(decision['field']+'.returned')))==pin(decision) and
                 pin(issued)==pin({k:v for k,v in decision.items() if k not in ('reply','value','wait_ns','ready_ns')}),
                 'decision drift')
    return rows


def run(args):
    order = schedule(args.phase,args.anchor,args.prior)
    root,source = args.root,args.source
    need(root.name==args.phase and root.resolve()==root and source.name=='trials' and
         source.resolve(strict=True)==source and root.parent!=source.parent and
         pin(order)==args.permit==pin(r.read(root.parent/(args.phase+'.permit'))),'unauthorized phase')
    root.mkdir()
    r.save(root/'grant.json',order)
    need(r.cpu.g.configure(root)==r.cpu.g.prior()['stack'],'bad stack')
    pool_run(root,source,order,args.peer,False)
    results = pool_run(root,source,order,None,True)
    r.save(root/'records.json',results)
    r.save(root/'complete.json',pin(results))
    print('SEALED',args.phase,len(results),pin(collect(root,order,source)),flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase',choices=('preflight','control','dev','transfer'))
    for field in ('root','source','peer'):
        parser.add_argument('--'+field,type=Path)
    for field in ('permit','anchor','prior'):
        parser.add_argument('--'+field)
    args = parser.parse_args()
    r.preflight()
    print('LIVE',pin(ph.roster()),pin(schedule('control')),flush=True)
    if args.phase!='preflight':
        run(args)
