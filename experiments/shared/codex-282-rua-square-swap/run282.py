"""Measure actual exchanged layouts. No flipping, task reuse or model access."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import gc
import multiprocessing
from pathlib import Path
import sys
import traceback

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan282 as plan
from plan282 import HERE,old,api,check,cpu,source,need,read,save,encode,sha

PLAN = '012cf1ad76ceaeabc7c16c505954467233d999b3d4fc2686d26a48c1fdb48c93'
PILOT281 = 'bdeb791228f062d35823bdf258aa3356324f4e696e59992f1efb22d0ad0f8f61'
RECEIPTS281 = '4520792a256324f33fd5893d74ee05a070f241b4150273d101f21216957948c0'
FRONT = 'agentview'


@lru_cache(None)
def registry():
    data = plan.build()
    need(check.pin(data)==PLAN and data['pilot']==[0,1,2,3],'roster drift')
    result = {}
    for j in data['jobs']:
        result.setdefault(j['slot'],[]).append(j)
    return result


def moments(mask,owners,areas):
    need(old.pixel_counts(mask,5,owners)==areas,'count mismatch')
    use = mask[:,:,1]==5
    roles = owners[mask[:,:,0][use]]
    columns = np.nonzero(use)[1]
    return [int(columns[roles==k].sum()) for k in (0,1)]


def original(root):
    """Read the already sealed private 281 evidence. Never open an environment."""
    lead = old.inspect(root,old.order('pilot',None))
    need(check.pin(lead)==PILOT281,'wrong source pilot')
    rows = lead+old.inspect(root,old.order('rest',PILOT281))
    need(check.pin(rows)==RECEIPTS281,'wrong source archive')
    result = []
    for row in rows:
        im = row['first']
        with np.load(root/row['ticket']['key']/'private.npz',allow_pickle=False) as z:
            sums = moments(z['mask'],z['owners'],im['pixels'])
        result.append(dict(key=row['ticket']['key'],pixels=im['pixels'],mask=im['mask'],x=sums,
                           front=im['views'][FRONT]['fields']['color'],receipt=check.pin(row)))
    verify_original(result)
    return result


def verify_original(result):
    need(len(result)==604,'incomplete source')
    for i,group in enumerate(registry().values()):
        block = result[4*i:4*i+4]
        need(len({check.pin([row[k] for k in ('pixels','x','mask','front')]) for row in block})==1,
             'source ambiguity')
        for j,r in zip(group,block,strict=True):
            need(r['key']==j['reference'] and set(r)=={'key','receipt','front','pixels','mask','x'} and
                 all(check.valid(r[k]) for k in ('mask','front','receipt')),'wrong original')
            api.orientation(r['pixels'],r['x'])


def order(phase,pilot,prior):
    need(check.valid(prior) and ((phase=='pilot' and pilot is None) or (phase=='rest' and check.valid(pilot))),
         'wrong phase or previous seal')
    slots = sorted(registry())
    ids = slots[:4] if phase=='pilot' else slots[4:]
    return dict(phase=phase,plan=PLAN,ids=ids,pilot=pilot,original=prior,
                jobs=check.pin([j['key'] for s in ids for j in registry()[s]]))


def ticket(j):
    return dict(key=j['key'],goal=j['goal'],request=j['request_id'],slot=j['slot'],plan=PLAN)


def flags(j,r):
    need(set(r)=={'ticket','physical','capture'} and encode(ticket(j))==encode(r['ticket']),'unknown receipt')
    snap = r['physical']
    why = cpu.check(api.SCENES[j['scene']],snap)
    src = source.source.physical()['rows'][j['slot']]['branches'][0]
    need(src['initial']!=snap['initial'] and src['state']['end']!=snap['state']['end'],'unchanged placement')
    v = r['capture']
    if why:
        need(v is None,'ineligible capture')
    else:
        need(set(v)=={'first','second','x','after','samples','engine'} and v['engine']=='mesa-llvmpipe' and
             v['after']==snap['state']['end'] and type(v['samples']) is int and v['samples']==0 and
             encode(v['first'])==encode(v['second']),'unstable sensor or state')
        check.inspect(v['first'])
        api.orientation(v['first']['pixels'],v['x'])
    return why


def group(jobs,rows,reference):
    need(len(jobs)==len(rows)==4 and [j['goal'] for j in jobs]==list(api.square.GOALS) and
         reference['key']==jobs[0]['reference'],'not an aligned square')
    issues = [flags(j,r) for j,r in zip(jobs,rows,strict=True)]
    need(len({check.pin([r['physical'],r['capture']]) for r in rows})==1,'instruction changed physics or views')
    reasons = list(issues[0])
    if min(reference['pixels'][:4])<check.MINIMUM:
        reasons.append('source_area')
    pair = None
    if not issues[0]:
        v = rows[0]['capture']
        im = v['first']
        if check.inspect(im):
            reasons.append('area')
        need(im['views'][FRONT]['fields']['color']!=reference['front'],'unchanged front')
        pair = [api.orientation(reference['pixels'],reference['x']),api.orientation(im['pixels'],v['x'])]
        if 0 in pair:
            reasons.append('small_gap')
        elif pair[0]!=-pair[1]:
            reasons.append('unchanged_order')
    return dict(reasons=sorted(reasons),order=pair)


def readback(folder,j):
    need(not (folder/'error.txt').exists() and read(folder/'ticket.json')==ticket(j)
         and sha((folder/'episode.bddl').read_bytes())==j['bddl_sha256'],'record changed')
    r = read(folder/'receipt.json')
    if flags(j,r):
        need(not (folder/'private.npz').exists(),'unexpected emission')
        return r
    v = r['capture']
    im = v['first']
    with np.load(folder/'private.npz',allow_pickle=False) as z:
        need(set(z.files)=={'mask','owners'}|{c+'_'+k for c in old.sensor.CAMERAS for k in old.sensor.FIELDS},
             'unexpected fields')
        need(sha(z['mask'].tobytes())==im['mask'] and moments(z['mask'],z['owners'],im['pixels'])==v['x'],
             'mask or side changed')
        for c in old.sensor.CAMERAS:
            fields = {k:z[c+'_'+k] for k in old.sensor.FIELDS}
            old.sensor.validate(fields)
            need({k:sha(x.tobytes()) for k,x in fields.items()}==im['views'][c]['fields'],'view mismatch')
    return r


def capture(folder,env,scene,snap):
    import mujoco as mj
    def state():
        return sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes())
    bound = snap['state']['end']
    need(state()==bound,'handover drift')
    model = env.sim.model._model
    model.vis.quality.offsamples = 0
    with mj.Renderer(model,height=256,width=256) as renderer:
        a,raw = old.sample(env,scene,renderer)
        need(state()==bound,'moved during first read')
        b,other = old.sample(env,scene,renderer)
        need(state()==bound and set(raw)==set(other) and all(raw[k].tobytes()==other[k].tobytes() for k in raw),
             'different repeated read')
    sums = moments(raw['mask'],raw['owners'],a['pixels'])
    with (folder/'private.npz').open('xb') as f:
        np.savez(f,**raw)
    return dict(first=a,second=b,x=sums,after=state(),samples=int(model.vis.quality.offsamples),engine='mesa-llvmpipe')


def execute(args):
    root,j = args
    folder = root/j['key']
    folder.mkdir()
    save(folder/'ticket.json',ticket(j))
    env = None
    try:
        scene = api.SCENES[j['scene']]
        m,text = scene.compile(0,j['goal'])
        file = folder/'episode.bddl'
        with file.open('xb') as f:
            f.write(text.encode())
        need(sha(file.read_bytes())==j['bddl_sha256'] and check.pin(m)==j['metadata'],'source drift')
        env = cpu.g.engine(file,j['seed'])
        snap = cpu.observe(env,scene)
        need(env.env.parsed_problem['goal_state']==m['predicates'],'different physics goal')
        view = None if cpu.check(scene,snap) else capture(folder,env,scene,snap)
        row = dict(ticket=ticket(j),physical=snap,capture=view)
        flags(j,row)
        save(folder/'receipt.json',row)
        need(encode(readback(folder,j))==encode(row),'private evidence drift')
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


def reference(root,prior):
    rows = read(root.parent/'original.json')
    verify_original(rows)
    need(check.pin(rows)==prior,'source side changed')
    return {j['key']:j for j in rows}


def inspect(root,assignment):
    session = root/assignment['phase']
    need(read(session/'assigned.json')==assignment==read(root.parent/(assignment['phase']+'.permit')),
         'schedule drift')
    orig = reference(root,assignment['original'])
    rows = []
    for slot in assignment['ids']:
        jobs = registry()[slot]
        block = [readback(root/j['key'],j) for j in jobs]
        group(jobs,block,orig[jobs[0]['reference']])
        rows.extend(block)
    need(encode(rows)==encode(read(session/'records.json')) and check.pin(rows)==read(session/'complete.json'),
         'incomplete receipts')
    return rows


def preflight():
    old.preflight()
    need(plan.native()==(PLAN,604) and len(registry())==151 and check.valid(RECEIPTS281),'source drift')
    print('SWAP',PLAN,604,flush=True)


def run(root,phase,pilot,prior,permit):
    preflight()
    need(root.is_absolute() and root==root.resolve() and root.name=='captures','unsafe destination')
    grant = order(phase,pilot,prior)
    need(check.pin(grant)==permit==check.pin(read(root.parent/(phase+'.permit'))),'wrong permit')
    ref = reference(root,prior)
    if phase=='pilot':
        root.mkdir()
    else:
        need(check.pin(inspect(root,order('pilot',None,prior)))==pilot,'wrong pilot')
    session = root/phase
    session.mkdir()
    save(session/'assigned.json',grant)
    need(cpu.g.configure(session)==cpu.g.prior()['stack'],'wrong stack')
    need(not any((root/j['key']).exists() or (root/j['key']).is_symlink()
                 for slot in grant['ids'] for j in registry()[slot]),'prior ticket')
    rows = []
    with ProcessPoolExecutor(max_workers=4,mp_context=multiprocessing.get_context('spawn'),
                             initializer=old.initialize) as pool:
        for slot in grant['ids']:
            jobs = registry()[slot]
            block = list(pool.map(execute,[(root,j) for j in jobs]))
            group(jobs,block,ref[jobs[0]['reference']])
            rows.extend(block)
            print('VERIFIED',slot,len(rows),flush=True)
    for slot in grant['ids']:
        for j in registry()[slot]:
            readback(root/j['key'],j)
    save(session/'records.json',rows)
    save(session/'complete.json',check.pin(rows))
    print('SEALED',phase,len(rows),check.pin(rows),flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('phase',choices=('preflight','original','pilot','rest'))
    p.add_argument('--root',type=Path)
    p.add_argument('--permit')
    p.add_argument('--pilot')
    p.add_argument('--prior')
    args = p.parse_args()
    if args.phase=='preflight':
        preflight()
    elif args.phase=='original':
        preflight()
        result = original(args.root)
        save(Path('original.json'),result)
        print('SOURCE',len(result),check.pin(result),flush=True)
    else:
        run(args.root,args.phase,args.pilot,args.prior,args.permit)
