"""Equal-size supervised fits. Every allowed view and demonstrated motion is committed first."""
import argparse
from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/'codex-404-rua-crossed-reference-parity'
sys.path[:0] = [str(HERE), str(OLD)]
import fit404 as base
from fit404 import canonical, digest, h, need, pairs, read, read400, save, select, sha, source

ROOMS = ('main','kitchen','living','study')
TEST = tuple(16*r+j for r in range(3) for j in range(4,12))
TRAIN = tuple(16*r+j for r in range(4) for j in (*range(4),*range(12,16)))
MODES = ('pooled','routed')
FILES = (OLD/'direct.py',HERE/'motor420.py',HERE/'upper420.py')
OLD_FIT = 'db762f0aa8b57106a02d23bdac52c653d83a49462a70237c498536283020616b'


def disjoint(train,test):
    for key in (lambda s:[s['id']],lambda s:[s['seed']],lambda s:s['requests'],lambda s:s['bddl'],
                lambda s:[s['screen']['start']['reset']],lambda s:s['screen']['rgb'].values(),
                lambda s:[tuple(sorted(s['items']))],lambda s:[tuple(x) for x in s['meanings']]):
        a,b = ({v for s in rows for v in key(s)} for rows in (train,test))
        need(a.isdisjoint(b),'development/test overlap')


def balanced(rows):
    examples = [tuple(m) for s in rows for m in s['meanings']]
    near = Counter((m[1],gap<0) for s in rows for m,gap in zip(s['meanings'],s['screen']['start']['gaps_um'],strict=True))
    motions = Counter((m[0],gap<0) for s in rows for m,gap in zip(s['meanings'],s['screen']['start']['gaps_um'],strict=True))
    slots = Counter((m[1],y<0) for s in rows for m,y in zip(s['meanings'],s['screen']['start']['sides_um'],strict=True))
    need(len(rows)==8 and len(set(examples))==4 and set(Counter(examples).values())=={4} and
         len(near)==len(slots)==8 and len(motions)==4 and set(near.values())==set(slots.values())=={2} and
         set(motions.values())=={4},'unbalanced commands or positions')
    return near,motions,slots


def schedule(cat):
    old = base.locked(cat)
    need(digest(read(OLD/'fit.json'))==OLD_FIT,'wrong prior fit')
    docs,summary = read400.collect()
    need(digest(summary)==base.SOURCE,'wrong controls')
    train,test = select(cat,TRAIN),select(cat,TEST)
    disjoint(train,test)
    for rooms,rows in ((ROOMS,train),(ROOMS[:3],test)):
        for room in rooms:
            need(balanced([s for s in rows if s['room']==room])==balanced(train[:8]),'margins changed')
    development = []
    for s in train:
        i = s['index']
        d = docs[i]
        need(d['index']==i and d['screens']==[s['screen']]*2 and s['room']==ROOMS[i//16],'wrong source')
        examples = [dict(key=a['key'],commands=a['motion']['commands'],side=j,meaning=s['meanings'][j],
                         toward='far' if s['screen']['start']['gaps_um'][j]<0 else 'near')
                    for j,a in enumerate(d['arms'][:2])]
        development.append(dict(index=i,screen=digest(s['screen']),front=s['screen']['rgb']['agentview'],
                                frame_key=digest([base.SCHEMA,'fit-image',s['requests']]),examples=examples))
    need(development[24:]==old['development'] and len({d['frame_key'] for d in development})==32 and
         len({a['key'] for d in development for a in d['examples']})==64,'prior study data or fit key mismatch')
    tests = {}
    for i,room in enumerate(ROOMS[:3]):
        targets = (room,ROOMS[(i-1)%3])
        tests[room] = {p:[s['id'] for s in test if s['room'] in targets and (s['index']%16==4)==(p=='pilot')]
                       for p in ('pilot','rest')}
    need(Counter(x for phases in tests.values() for ids in phases.values() for x in ids)==
         Counter({s['id']:2 for s in test}),'bad rotation')
    return dict(archive=h.ARCHIVE,host=h.host_pin(),controls=base.SOURCE,old_fit=OLD_FIT,
                sources={f.name:source(f) for f in (*FILES,HERE/'fit420.py',OLD/'fit404.py')},
                development=development,tests=tests,variants=list(MODES))


def locked(cat):
    design = schedule(cat)
    need(read(HERE/'design.json')==design,'design changed')
    return design


def permission(design):
    return dict(plan=digest(design),views=[d['frame_key'] for d in design['development'][:24]],
                training=[a['key'] for d in design['development'] for a in d['examples']])


def folder_for(parent,i):
    need(i in TRAIN,'forbidden demonstration')
    phase = 'pilot' if i in read400.PILOT else 'tail'
    return parent/f'MOR-400-{phase}-d36c178d4f22'/str(i)


def demo(parent,d,a):
    folder = folder_for(parent,d['index'])/a['key']
    need(read(folder/'issued.spent')==read(folder/'replay.spent')==a['key'],'missing confirmation')
    payload = (folder/'applied.bin').read_bytes()
    need(len(payload)==280*28 and sha(payload)==a['commands'],'wrong demonstration')
    return payload


def view(root,d):
    folder = root/d['frame_key']
    need(read(folder/'view.spent')==d['frame_key'] and read(folder/'verified.json')==d['screen'],'unverified view')
    rgb = (folder/'front.bin').read_bytes()
    need(len(rgb)==256*256*3 and sha(rgb)==d['front'],'wrong development RGB')
    return rgb


def capture_one(folder,s,job,d):
    import gc
    import mujoco as mj
    import vla_diag_pair_runtime as rt
    gc.collect()
    need(d['index']==s['index'] and d['index'] in TRAIN[:24] and job['side']==0 and job['pair']==s['id'] and
         read(folder/'view.spent')==d['frame_key']==folder.name,'wrong or spent image')
    with rt.scene(folder,s,job,False) as (m,_,initial),mj.Renderer(m.m,height=256,width=256) as renderer:
        cams = rt.Cameras(m,renderer,initial)
        front = cams.capture('agentview').tobytes()
        cams.capture('robot0_eye_in_hand')
        need(digest(cams.screen)==d['screen'] and sha(front)==d['front'],'initial image drift')
        with (folder/'front.bin').open('xb') as f:
            f.write(front)
        return digest(cams.screen)


def capture(cat,design,parent,study,root):
    import os
    import multiprocessing as mp
    from concurrent.futures import ProcessPoolExecutor
    import run367 as sim
    need(not root.exists() and not root.is_relative_to(h.ROOT) and
         read(HERE/'images.release.json')==permission(design) and not (HERE/'fit.json').exists(),'not released')
    need(digest(read(study/'fit.json'))==OLD_FIT,'wrong previous store')
    for d in design['development']:
        for a in d['examples']:
            demo(parent,d,a)
        if d['index']>=48:
            view(study,d)
    os.environ.update(sim.platform.environment(root))
    for k in ('MUJOCO_EGL_DEVICE_ID','PYOPENGL_PLATFORM','ATLAS_POLICY_DEVICE'):
        os.environ.pop(k,None)
    sim.profile()
    root.mkdir(exist_ok=False)
    save(root/'design.json',design)
    with ProcessPoolExecutor(max_workers=1,mp_context=mp.get_context('spawn'),initializer=sim.initialize,
                             initargs=(root,sim.locked())) as pool:
        for d,s in zip(design['development'][:24],select(cat,TRAIN[:24]),strict=True):
            need(not (root/'STOP').exists(),'stopped')
            folder = root/d['frame_key']
            folder.mkdir(exist_ok=False)
            save(folder/'view.spent',d['frame_key'])
            first = pairs.registration(cat,digest(design),[s['id']])['jobs'][0]
            tag = pool.submit(capture_one,folder,s,first,d).result()
            need(tag==d['screen'],'initial view mismatch')
            save(folder/'verified.json',tag)
            print('confirmed',s['id'],flush=True)


def learn(parent,images,examples):
    import numpy as np
    from direct import parse,feature
    features = []
    pixels = [[[] for _ in range(2)] for _ in range(4)]
    motion = [[[] for _ in range(2)] for _ in range(2)]
    for d in examples:
        f = feature(np.frombuffer(view(images,d),np.uint8).reshape(256,256,3))
        features.append(f)
        for a in d['examples']:
            task,_ = read400.task.generate(d['index'],a['side'])
            m,r = parse(task['instruction'])
            k = int(a['toward']=='far')
            pixels[r][k].append(f)
            motion[m][k].append(np.frombuffer(demo(parent,d,a),'<f4').reshape(280,7))
    need(np.shape(motion)==(2,2,4,280,7) and np.shape(pixels)==(4,2,2,64,64,3),'unbalanced supervision')
    return np.sum(features,axis=0,dtype='<i4'),np.sum(pixels,axis=2,dtype='<i4'),np.asarray(motion)


def banks(actions):
    import numpy as np
    need(actions.shape==(2,2,2,4,280,7) and np.isfinite(actions).all() and np.max(np.abs(actions))<=1,'bad demos')
    return dict(pooled=actions.mean(axis=(0,3),dtype=np.float64).astype('<f4')[None],
                routed=actions.mean(axis=3,dtype=np.float64).astype('<f4'))


def fit(design,parent,study,root):
    import numpy as np
    need(read(root/'design.json')==design and not (root/'STOP').exists(),'wrong fit')
    dev = design['development']
    learned = [learn(parent,study if i==3 else root,dev[8*i:8*i+8]) for i in range(4)]
    result = {}
    prior = read(OLD/'fit.json')
    for i,room in enumerate(ROOMS[:3]):
        center,visual,actions = [np.stack(pair,axis=0) for pair in zip(learned[3],learned[i],strict=True)]
        for mode,motor in banks(actions).items():
            files = {'centers.bin':center.tobytes(),'visual.bin':visual.tobytes(),'motor.bin':motor.tobytes()}
            heads = [[[sha(a.tobytes()) for a in group] for group in bank] for bank in motor]
            names = [name for bank in heads for group in bank for name in group]
            need(len(set(names))==len(names) and not set(names).intersection(a['commands'] for d in dev for a in d['examples']),
                 'ambiguous head or verbatim demonstration')
            need(sha(visual[0].tobytes())==prior['actor_files']['visual.bin'] and
                 (mode=='pooled' or heads[0]==prior['heads']),'different study estimate')
            name = room+'-'+mode
            target = root/name
            target.mkdir(exist_ok=False)
            for file in FILES:
                with (target/file.name).open('xb') as out:
                    out.write(file.read_bytes())
            for key,val in files.items():
                with (target/key).open('xb') as out:
                    out.write(val)
            result[name] = dict(rooms=['study',room],mode=mode,plan=digest(design),heads=heads,
                                files={k:sha(v) for k,v in files.items()})
    save(root/'fit.json',result)
    save(HERE/'fit.json',result)
    print('fit',digest(result))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    op = cli.add_mutually_exclusive_group()
    op.add_argument('--freeze',action='store_true')
    op.add_argument('--release',action='store_true')
    op.add_argument('--capture-fit',type=Path,nargs=3,metavar=('DEMO_PARENT','STUDY','NEW_PRIVATE'))
    opt = cli.parse_args()
    cat = h.catalog(opt.archive)
    if opt.freeze:
        save(HERE/'design.json',schedule(cat))
    design = locked(cat)
    print('design',digest(design),flush=True)
    if opt.release:
        save(HERE/'images.release.json',permission(design))
    if opt.capture_fit:
        args = tuple(p.resolve() for p in opt.capture_fit)
        capture(cat,design,*args)
        fit(design,*args)
