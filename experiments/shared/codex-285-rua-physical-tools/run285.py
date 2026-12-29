"""No new prompts: execute each tool once on each admitted exchanged reset and replay its continuous tape."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import gc
import gzip
import json
import multiprocessing
import os
from pathlib import Path
import sys
import traceback

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-282-rua-square-swap'))
import run282 as swap
from run282 import api,cpu,need,sha,encode,read,save
import run267 as split
import run270 as shared

VERSION = 'two-bin-physical-delegation-v1'
PARENT = '3173d6d13973c792c26a9ab83bdd636aa93b2eec3ef745f44babb7cef82c0fa3'
SOURCE = '773bfd0cedc21a64f2cb66119d4a72ba0f37b733774562411b2a8836af049db7'
FIRST = 16
PLAN = '49eea6459026400c1753540440aee0ca2720bf46f56e9d7eaf3d9908c83a04f3'


def pin(doc):
    return sha(encode(doc))


def load(folder,name):
    data = gzip.decompress((folder/(name+'.json.gz')).read_bytes())
    doc = json.loads(data)
    need(data==encode(doc)+b'\n','incomplete file')
    return doc


def entry(j,snapshot):
    record = dict(slot=j['slot'],scene=j['scene'],goal=j['goal'],seed=j['seed'],camera=j['key'],
                  request=j['request_id'],bddl=j['bddl_sha256'],reset=pin(snapshot),tool=api.route(j['goal'],-1))
    return dict(record,key=pin([VERSION,PARENT,split.PLAN,shared.PLAN,record]))


@lru_cache(None)
def build():
    original = load(swap.HERE,'original')
    rows = load(swap.HERE,'pilot')+load(swap.HERE,'rest')
    need(pin(original)==SOURCE and pin(rows)==PARENT and len(original)==len(rows)==604,'source mismatch')
    swap.verify_original(original)
    jobs,excluded = [],[]
    for i,(slot,group) in enumerate(swap.registry().items()):
        block = rows[4*i:4*i+4]
        audit = swap.group(group,block,original[4*i])
        if audit['reasons']:
            excluded.append(slot)
            continue
        need(audit['order']==[1,-1],'different orientation')
        for j,r in zip(group,block,strict=True):
            jobs.append(entry(j,r['physical']))
    need(excluded==[85] and len(jobs)==600 and all(len({j[k] for j in jobs})==600 for k in
         ('camera','key','request','bddl')) and len({j['reset'] for j in jobs})==150,'incomplete roster')
    return jobs


def job(i):
    need(type(i) is int and 0<=i<600,'unknown branch')
    return build()[i]


def order(phase,pilot=None):
    need(pin(build())==PLAN and ((phase=='pilot' and pilot is None) or
         (phase=='rest' and swap.check.valid(pilot))),'wrong order')
    ids = list(range(FIRST) if phase=='pilot' else range(FIRST,600))
    return dict(phase=phase,parent=PARENT,plan=PLAN,ids=ids,pilot=pilot)


def ticket(i):
    return dict(index=i,key=job(i)['key'],roster=PLAN)


def vocabulary(scene,goal):
    # The old split scorer requires its exact registered object. Nothing here sets poses or BDDL.
    v = split.p.tables.SCENES[scene.id]
    need(goal in api.square.SPLIT and scene.objects==v.objects and scene.assignments(goal)==v.assignments(goal)
         and all(scene.detail(k)==v.detail(k) for k in (goal,*split.judge.ATOMS)),'changed object or goal')
    return v


def inspect(i,row):
    j = job(i)
    need(set(row)=={'ticket','physical','replay'} and encode(row['ticket'])==encode(ticket(i)) and
         row['replay']==pin(row['physical']),'unbound receipt')
    d = row['physical']
    keys = {'commands','states','streams','events','reset','sim_us'}
    need(d['reset']==j['reset'] and type(d['sim_us']) is int and d['sim_us']==28_000_000 and
         all(swap.check.valid(d[k]) for k in ('commands','states')),'wrong trajectory or clock')
    if j['goal'] in api.square.SHARED:
        pts = d['release_mm']
        need(set(d)==keys|{'release_mm'} and len(pts)==2 and all(len(pt)==2 and
             all(type(v) is int and abs(v)<5000 for v in pt) for pt in pts),'invalid drop points')
        span = 120 if j['goal']=='ap-bp' else 56*np.sqrt(2)
        need(abs(float(np.linalg.norm(np.diff(pts,axis=0)))-span)<2,'different spacing')
        return shared.witness(j,d['streams'],d['events'])
    need(set(d)==keys,'unexpected fields')
    v = vocabulary(api.SCENES[j['scene']],j['goal'])
    return split.judge.witness(split.plan.vocabulary(v),j['goal'],d['streams'],d['events'])


def handover(j,folder,replay):
    scene = api.SCENES[j['scene']]
    meta,text = scene.compile(0,j['goal'])
    path = folder/'episode.bddl'
    if not replay:
        with path.open('xb') as f:
            f.write(text.encode())
    need(sha(path.read_bytes())==j['bddl']==meta['bddl_sha256'] and meta['seed']==j['seed'] and
         meta['request_id']==j['request'],'different branch')
    env = cpu.g.engine(path,j['seed'])
    try:
        snapshot = cpu.observe(env,scene)
        need(not cpu.check(scene,snapshot) and pin(snapshot)==j['reset'] and
             env.env.parsed_problem['goal_state']==meta['predicates'],'different reset or predicates')
        return env,scene
    except BaseException:
        env.close()
        raise


def execute(payload):
    root,i,replay = payload
    j = job(i)
    folder = root/j['key']
    config = root/('pilot' if i<FIRST else 'rest')/'config'
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and 'torch' not in sys.modules and
         os.environ.get('LIBERO_CONFIG_PATH')==str(config) and (config/'config.yaml').is_file(),'runtime mismatch')
    if replay:
        need(read(folder/'ticket.json')==ticket(i),'different original')
        save(folder/'replay.lock',ticket(i))
    else:
        folder.mkdir()
        save(folder/'ticket.json',ticket(i))
    env = None
    try:
        env,scene = handover(j,folder,replay)
        tape = np.load(folder/'actions.npy',allow_pickle=False) if replay else None
        if j['goal'] in api.square.SHARED:
            result,u = shared.episode(env,scene,j,j['reset'],tape)
        else:
            result,u = split.episode(env,vocabulary(scene,j['goal']),j['goal'],tape)
            result['reset'] = j['reset']
        need(u.shape==(560,7) and u.dtype==np.float32 and result['commands']==sha(u.tobytes()),'wrong commands')
        if not replay:
            with (folder/'actions.npy').open('xb') as stream:
                np.save(stream,u,allow_pickle=False)
            save(folder/'primary.json',result)
            return j['key']
        need(u.tobytes()==tape.tobytes() and encode(result)==encode(read(folder/'primary.json')),'replay mismatch')
        row = dict(ticket=ticket(i),physical=result,replay=pin(result))
        inspect(i,row)
        save(folder/'receipt.json',row)
        return row
    except BaseException:
        (folder/'error.txt').write_text(traceback.format_exc(),encoding='utf8')
        raise
    finally:
        if env is not None:
            env.close()
        del env
        gc.collect()


def collect(root,grant):
    session = root/grant['phase']
    need(encode(read(session/'assigned.json'))==encode(grant)==encode(read(root.parent/(grant['phase']+'.permit'))),
         'wrong permit')
    rows = read(session/'records.json')
    need(pin(rows)==read(session/'complete.json'),'invalid seal')
    for i,row in zip(grant['ids'],rows,strict=True):
        folder = root/job(i)['key']
        inspect(i,row)
        tape = np.load(folder/'actions.npy',allow_pickle=False)
        need(not (folder/'error.txt').exists() and tape.shape==(560,7) and tape.dtype==np.float32 and
             sha(tape.tobytes())==row['physical']['commands'] and sha((folder/'episode.bddl').read_bytes())==job(i)['bddl']
             and encode(row['physical'])==encode(read(folder/'primary.json')) and
             encode(row['ticket'])==encode(read(folder/'ticket.json'))==encode(read(folder/'replay.lock'))
             and encode(row)==encode(read(folder/'receipt.json')),'unverified evidence')
    return rows


def preflight():
    swap.preflight()
    need(pin(build())==PLAN and not {'torch','libero','mujoco','robosuite'} & set(sys.modules),'bad preflight')
    print('PHYSICAL',PLAN,len(build()),flush=True)


def run(root,phase,pilot,permit):
    preflight()
    grant = order(phase,pilot)
    need(root.is_absolute() and root.resolve()==root and root.name=='trials' and
         pin(grant)==permit==pin(read(root.parent/(phase+'.permit'))),'permission mismatch')
    if phase=='pilot':
        root.mkdir()
    else:
        need(pin(collect(root,order('pilot')))==pilot,'different pilot seal')
    session = root/phase
    session.mkdir()
    save(session/'assigned.json',grant)
    need(cpu.g.configure(session)==cpu.g.prior()['stack'],'changed stack')
    ids = grant['ids']
    need(not any((root/job(i)['key']).exists() or (root/job(i)['key']).is_symlink() for i in ids),'prior attempt')
    for replay in (False,True):
        results = []
        with ProcessPoolExecutor(max_workers=4,mp_context=multiprocessing.get_context('spawn')) as pool:
            for offset in range(0,len(ids),4):
                batch = ids[offset:offset+4]
                for i,row in zip(batch,pool.map(execute,[(root,i,replay) for i in batch]),strict=True):
                    results.append(row)
                    print('REPLAY' if replay else 'PRIMARY',i,flush=True)
        if not replay:
            need(results==[job(i)['key'] for i in ids],'wrong order')
    save(session/'records.json',results)
    save(session/'complete.json',pin(results))
    rows = collect(root,grant)
    print('SEALED',phase,len(rows),pin(rows),flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('phase',choices=('preflight','pilot','rest'))
    p.add_argument('--root',type=Path)
    p.add_argument('--permit')
    p.add_argument('--pilot')
    args = p.parse_args()
    if args.phase=='preflight':
        preflight()
    else:
        run(args.root,args.phase,args.pilot,args.permit)
