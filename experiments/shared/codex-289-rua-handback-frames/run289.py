"""Replay sealed continuous actions once with a non-advancing software sensor at two fixed times."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import gc
import multiprocessing
import os
from pathlib import Path
import sys
import traceback
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-285-rua-physical-tools'))
import run285 as original
from run285 import swap,cpu,need,pin,sha,read,save,encode
import vla_diag_rua_handback_frames as check

sensor = swap.old.sensor
PARENT = HERE.parent/'codex-288-rua-handback-window'
FIRST = 8


@lru_cache(None)
def roster():
    rows = check.orders(original.load(PARENT,'prefixes'))
    need(len(rows)==300 and pin(original.build())==original.PLAN,'unregistered roster')
    for i,t in enumerate(rows):
        s = t['source']
        j = original.job(s['index'])
        need(j['key']==s['key'] and j['goal']==('ap-br','ar-bp')[i%2] and (j['slot']<4)==(i<FIRST),
             'different split branch')
    return rows


def order(phase,pilot=None):
    need((phase=='pilot' and pilot is None) or (phase=='rest' and check.digest(pilot)),'missing stage seal')
    return dict(plan=pin(roster()),phase=phase,pilot=pilot,ids=list(range(FIRST) if phase=='pilot' else range(FIRST,300)))


def original_evidence(source,ticket):
    s = ticket['source']
    folder = source/s['key']
    need(source.resolve(strict=True)==source and source.is_absolute() and
         all((folder/n).resolve(strict=True)==folder/n for n in ('actions.npy','receipt.json','episode.bddl')),
         'unexpected archive path')
    raw = read(folder/'receipt.json')
    need(raw['ticket']==original.ticket(s['index']) and pin(raw['physical'])==raw['replay']==s['receipt'] and
         raw['physical']['commands']==s['commands'],'different source')
    return folder,raw


def state(env):
    return sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes())


def images(env,renderer):
    return {c+'_color':sensor.observe(env,c,renderer)['color'] for c in sensor.CAMERAS}


def colors(raw):
    need(set(raw)=={c+'_color' for c in sensor.CAMERAS} and all(v.dtype==np.uint8 and v.shape==(256,256,3)
         and v.std()>1 for v in raw.values()),'invalid image')
    return [sha(raw[c+'_color'].tobytes()) for c in sensor.CAMERAS]


def sample(root,ticket,env,tick):
    import mujoco as mj
    before = state(env)
    model = env.sim.model._model
    model.vis.quality.offsamples = 0
    with mj.Renderer(model,height=256,width=256) as renderer:
        a = images(env,renderer)
        mid = state(env)
        b = images(env,renderer)
    after = state(env)
    need(before==mid==after and all(x.tobytes()==b[k].tobytes() for k,x in a.items()),'sensor side effect')
    key = check.sample_key(ticket,tick)
    dst = root/key
    dst.mkdir()
    with (dst/'private.npz').open('xb') as f:
        np.savez(f,**a)
    return dict(tick=tick,capture=key,before=before,after_first=mid,after_second=after,rgb=colors(a),repeat=colors(b))


def execute(args):
    root,source,i = args
    ticket = roster()[i]
    config = root/('pilot' if i<FIRST else 'rest')/'config'
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and 'torch' not in sys.modules and
         os.environ.get('LIBERO_CONFIG_PATH')==str(config) and (config/'config.yaml').is_file(),'bad runtime')
    folder = root/ticket['token']
    folder.mkdir()
    save(folder/'ticket.json',ticket)
    env = None
    try:
        src,old = original_evidence(source,ticket)
        s = ticket['source']
        tape = np.load(src/'actions.npy',allow_pickle=False)
        need(tape.shape==(560,7) and tape.dtype==np.dtype('<f4') and sha(tape.tobytes())==s['commands'] and
             sha(tape[:280].tobytes())==s['prefix'] and tape[219,-1]==1 and tape[220,-1]==-1,'bad tape')
        j = original.job(s['index'])
        env,scene = original.handover(j,src,True)
        step = env.env.step
        calls,views = [],[]
        def observed(u):
            need(u.tobytes()==tape[len(calls)].tobytes(),'command changed')
            v = step(u)
            calls.append(state(env))
            if len(calls) in check.TICKS:
                views.append(sample(root,ticket,env,len(calls)))
            return v
        env.env.step = observed
        data,used = original.split.episode(env,original.vocabulary(scene,j['goal']),j['goal'],tape)
        data['reset'] = j['reset']
        need(used.tobytes()==tape.tobytes() and len(calls)==560 and pin(calls)==data['states'] and
             encode(data)==encode(old['physical']),'replay diverged')
        row = dict(ticket=ticket,views=views,engine='mesa-llvmpipe',states=data['states'],replay=pin(data))
        check.verify(ticket,row,old['physical']['states'])
        save(folder/'receipt.json',row)
        return row
    except BaseException:
        with (folder/'error.txt').open('x',encoding='utf8') as f:
            f.write(traceback.format_exc())
        raise
    finally:
        if env is not None:
            env.close()
        del env
        gc.collect()


def collect(root,grant,source):
    session = root/grant['phase']
    need(encode(read(session/'assigned.json'))==encode(grant)==encode(read(root.parent/(grant['phase']+'.permit'))),
         'unexpected assignment')
    rows = read(session/'records.json')
    need(pin(rows)==read(session/'complete.json'),'unsealed')
    for i,row in zip(grant['ids'],rows,strict=True):
        t = roster()[i]
        _,old = original_evidence(source,t)
        check.verify(t,row,old['physical']['states'])
        folder = root/t['token']
        need(read(folder/'ticket.json')==t and encode(read(folder/'receipt.json'))==encode(row) and
             not (folder/'error.txt').exists(),'receipt drift')
        for v in row['views']:
            path = root/v['capture']/'private.npz'
            need(path.resolve(strict=True)==path,'indirect file')
            with np.load(path,allow_pickle=False) as raw:
                need(colors(dict(raw))==v['rgb'],'bad capture')
    return rows


def preflight():
    original.preflight()
    print('FRAMES',pin(roster()),len(roster()),flush=True)


def run(root,source,phase,pilot,permit):
    preflight()
    job = order(phase,pilot)
    need(root.name=='trials' and root.resolve()==root and source.name=='trials' and source.resolve()==source and
         root.parent!=source.parent and pin(job)==permit==pin(read(root.parent/(phase+'.permit'))),'authorization')
    if phase=='pilot':
        root.mkdir()
    else:
        need(pin(collect(root,order('pilot'),source))==pilot,'pilot mismatch')
    target = root/phase
    target.mkdir()
    save(target/'assigned.json',job)
    need(cpu.g.configure(target)==cpu.g.prior()['stack'],'changed stack')
    ids = job['ids']
    for i in ids:
        t = roster()[i]
        for k in [t['token']]+[check.sample_key(t,j) for j in check.TICKS]:
            need(not (root/k).exists() and not (root/k).is_symlink(),'prior attempt')
    rows = []
    with ProcessPoolExecutor(max_workers=4,mp_context=multiprocessing.get_context('spawn'),
                             initializer=swap.old.initialize) as pool:
        for n in range(0,len(ids),4):
            rows.extend(pool.map(execute,[(root,source,i) for i in ids[n:n+4]]))
            print('CAPTURED',len(rows),flush=True)
    save(target/'records.json',rows)
    save(target/'complete.json',pin(rows))
    collect(root,job,source)
    print('SEALED',phase,len(rows),pin(rows),flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('phase',choices=('preflight','pilot','rest'))
    for k in ('root','source'):
        p.add_argument('--'+k,type=Path)
    p.add_argument('--permit')
    p.add_argument('--pilot')
    args = p.parse_args()
    if args.phase=='preflight':
        preflight()
    else:
        run(args.root,args.source,args.phase,args.pilot,args.permit)
