"""Freeze the crossing before opening demonstration tapes. No test tapes are needed."""
import argparse
from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE),str(ROOT/'scripts'),str(HERE.parent/'codex-400-atlas-reference-clearance')]
import vla_diag_pair_host as h
from vla_diag_pair_host import canonical, digest, need, pairs, read, save, sha, source
import read400

TRAIN = (48,49,50,51,60,61,62,63)
PILOT = (52,56)
REST = (53,54,55,57,58,59)
TEST = tuple(sorted(PILOT+REST))
SOURCE = '233d50e2a10be973c2cc127788172101e881dd696870f616f5df6989d55d7572'
SCHEMA = 'atlas-study-crossed-reference-v1'


def split(a,b):
    def codes(rows):
        names = [m for s in rows for m in s['meanings']]
        need(len(rows)==8 and len(names)==16 and set(Counter(map(tuple,names)).values())=={4} and
             len(set(map(tuple,names)))==4 and all(s['code']=='400' and s['room']=='study' for s in rows),
             'imbalanced study sample')
        return dict(movers=Counter(m[0] for m in names),refs=Counter(m[1] for m in names),
                    signs=Counter('near' if g>0 else 'far' for s in rows for g in s['screen']['start']['gaps_um']))
    need(codes(a)==codes(b),'changed component distribution')
    for key in (lambda s:[s['id']],lambda s:[s['seed']],lambda s:[s['screen']['start']['reset']],
                lambda s:[s['screen']['rgb']['agentview']],lambda s:s['requests'],lambda s:[tuple(s['items'])],
                lambda s:[tuple(m) for m in s['meanings']]):
        train,test = ({u for s in rows for u in key(s)} for rows in (a,b))
        need(train.isdisjoint(test),'training/test overlap')
    return codes(a)


def select(cat,indices):
    return pairs.select(cat,[f'400-{i:02d}' for i in indices])


def schedule(cat):
    docs,summary = read400.collect()
    need(digest(summary)==SOURCE,'changed physical controls')
    a,b = select(cat,TRAIN),select(cat,TEST)
    counts = split(a,b)
    dev = []
    for s in a:
        i = s['index']
        d = docs[i]
        need(s['screen']==d['screens'][0]==d['screens'][1],'wrong reset')
        demos = []
        for j,arm in enumerate(d['arms'][:2]):
            g = s['screen']['start']['gaps_um'][j]
            demos.append(dict(key=arm['key'],commands=arm['motion']['commands'],side=j,
                              toward='far' if g<0 else 'near',meaning=s['meanings'][j]))
        dev.append(dict(index=i,screen=digest(s['screen']),frame_key=digest([SCHEMA,'fit-image',s['requests']]),
                        front=s['screen']['rgb']['agentview'],examples=demos))
    keys = {d['frame_key'] for d in dev}
    need(len(keys)==8 and not keys.intersection(r['key'] for d in docs for r in d['arms']), 'duplicate developer view key')
    return dict(version=SCHEMA,archive=h.ARCHIVE,base=SOURCE,component_counts=counts,host=h.host_pin(),
                sources={k:source(HERE/k) for k in ('fit404.py','direct.py','hybrid.py')},
                development=dev,pilot=list(PILOT),rest=list(REST),test_semantics=[s['meanings'] for s in b])


def locked(cat):
    plan = schedule(cat)
    need(canonical(plan)==canonical(read(HERE/'training.json')), 'changed training design')
    return plan


def previous(base,i):
    need(i in TRAIN,'no test demonstrations')
    phase = 'pilot' if i in read400.PILOT else 'tail'
    return base/f'MOR-400-{phase}-d36c178d4f22'/str(i)


def controls(base,plan):
    for d in plan['development']:
        src = previous(base,d['index'])
        for a in d['examples']:
            folder = src/a['key']
            need(read(folder/'issued.spent')==read(folder/'replay.spent')==a['key'],'unconfirmed source')
            raw = (folder/'applied.bin').read_bytes()
            need(len(raw)==280*28 and sha(raw)==a['commands'], 'changed source command bytes')
            yield raw


def image(root,s,job,d):
    import gc
    import mujoco as mj
    import vla_diag_pair_runtime as rt
    gc.collect()
    need(s['index'] in TRAIN and job['pair']==s['id'] and job['side']==0 and
         read(root/'view.spent')==d['frame_key']==root.name, 'unregistered initial view')
    with rt.scene(root,s,job,False) as (m,_,start),mj.Renderer(m.m,height=256,width=256) as renderer:
        sensors = rt.Cameras(m,renderer,start)
        front = sensors.capture('agentview')
        sensors.capture('robot0_eye_in_hand')
        need(digest(sensors.screen)==d['screen'] and sha(front.tobytes())==d['front'], 'unmatched developer view')
        with (root/'front.bin').open('xb') as out:
            out.write(front.tobytes())
        return digest(sensors.screen)


def capture(cat,plan,base,root):
    import os
    import multiprocessing as mp
    from concurrent.futures import ProcessPoolExecutor
    import run367 as sim
    need(root.is_absolute() and not root.is_relative_to(ROOT) and not root.exists(), 'fresh external root required')
    need(sum(1 for _ in controls(base,plan))==16,'missing raw demos')
    need(read(HERE/'images.release.json')==dict(plan=digest(plan),keys=[x['frame_key'] for x in plan['development']]),
         'unauthorized images')
    os.environ.update(sim.platform.environment(root))
    for k in ('MUJOCO_EGL_DEVICE_ID','PYOPENGL_PLATFORM','ATLAS_POLICY_DEVICE'):
        os.environ.pop(k,None)
    sim.profile()
    root.mkdir(exist_ok=False)
    save(root/'training.json',plan)
    with ProcessPoolExecutor(max_workers=1,mp_context=mp.get_context('spawn'),initializer=sim.initialize,
                             initargs=(root,sim.locked())) as pool:
        for d,s in zip(plan['development'],select(cat,TRAIN),strict=True):
            need(not (root/'STOP').exists() and d['index']==s['index'],'stopped or wrong development job')
            unit = root/d['frame_key']
            unit.mkdir(exist_ok=False)
            save(unit/'view.spent',d['frame_key'])
            j = pairs.registration(cat,digest(plan),[s['id']])['jobs'][0]
            actual = pool.submit(image,unit,s,j,d).result()
            need(actual==d['screen'],'image receipt drift')
            save(unit/'verified.json',actual)
            print('measured',s['id'],flush=True)


def fit(plan,base,root):
    import numpy as np
    from direct import MOVERS, REFS, feature, parse
    need(read(root/'training.json')==plan, 'changed development roster')
    pixels = [[[] for _ in range(2)] for _ in REFS]
    actions = [[[] for _ in range(2)] for _ in MOVERS]
    tapes = iter(controls(base,plan))
    for d in plan['development']:
        folder = root/d['frame_key']
        raw = (folder/'front.bin').read_bytes()
        need(read(folder/'view.spent')==d['frame_key'] and read(folder/'verified.json')==d['screen'] and
             sha(raw)==d['front'],'wrong image')
        rgb = np.frombuffer(raw,np.uint8).reshape(256,256,3)
        for a in d['examples']:
            meta,_ = read400.task.generate(d['index'],a['side'])
            m,r = parse(meta['instruction'])
            k = int(a['toward']=='far')
            pixels[r][k].append(feature(rgb))
            actions[m][k].append(np.frombuffer(next(tapes),'<f4').reshape(280,7))
    need(all(len(group)==n for groups,n in [(pixels,2),(actions,4)] for item in groups for group in item),
         'unbalanced classes')
    visual = np.sum(np.asarray(pixels),axis=2,dtype='<i4')
    motor = np.asarray(actions).mean(axis=2,dtype=np.float64).astype('<f4')
    need(motor.shape==(2,2,280,7) and np.isfinite(motor).all() and np.max(np.abs(motor))<=1,'bad motor fit')
    bank = {'visual.bin':visual.tobytes(),'motor.bin':motor.tobytes()}
    info = dict(plan=digest(plan),actor_files={k:sha(v) for k,v in bank.items()},
                heads=[[sha(row.tobytes()) for row in group] for group in motor],
                classes=[[sha(row.tobytes()) for row in group] for group in visual])
    need(len(set(sum(info['heads'],[])))==4 and not set(sum(info['heads'],[])).intersection(
        x['commands'] for d in plan['development'] for x in d['examples']), 'duplicate motor or verbatim demonstration')
    dest = root/'actor'
    dest.mkdir(exist_ok=False)
    for name,data in bank.items():
        with (dest/name).open('xb') as out:
            out.write(data)
    for name in ('direct.py','hybrid.py'):
        with (dest/name).open('xb') as out:
            out.write((HERE/name).read_bytes())
    save(root/'fit.json',info)
    print('fit',digest(info))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    modes = cli.add_mutually_exclusive_group()
    modes.add_argument('--freeze',action='store_true')
    modes.add_argument('--fit',nargs=2,type=Path,metavar=('DEMO_PARENT','PRIVATE'))
    opt = cli.parse_args()
    book = h.catalog(opt.archive)
    if opt.freeze:
        save(HERE/'training.json',schedule(book))
    design = locked(book)
    print('training',digest(design),design['component_counts'],flush=True)
    if opt.fit:
        need(not (HERE/'fit.json').exists(), 'already fitted')
        base,root = (p.resolve() for p in opt.fit)
        capture(book,design,base,root)
        fit(design,base,root)
