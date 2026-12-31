"""Fit the visual specialist on exactly the 372 training split, without any evaluation image."""
import argparse
import gc
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PREV = HERE.parent/'codex-369-rua-alignment-authority'
P372 = HERE.parent/'codex-372-rua-frame-transfer'
sys.path[:0] = [str(HERE),str(P372)]
import read372 as prior
from read372 import f
import policy374 as policy
from policy374 import enc,need,sha
from fit372 import env,file_sha,pin,read,save,valid

OLD = '440a2ded4eea92c3b5d55841eae7b67265c28d3586121e9156b968ec06f2df32'
CHECK = '3b0f883349d8090507535d823138bb4590ce4d3c46a85f8cc311a4f3a325c469'


def spec():
    result = prior.fit()
    groups = f.check_scope()['groups']
    source = [HERE/'brain374.py',HERE/'policy374.py',PREV/'brain369.py',PREV/'policy369.py']
    pixels = [[i,env.front(i)] for i in f.TRAIN]
    by_slot = [[[i for i,j,d in group if (i>=72)==b] for group in groups] for b in (False,True)]
    need(len({i for i,h in pixels})==32 and all(len(pair)==len(set(pair))==2
         for part in by_slot for pair in part) and pin(read(PREV/'gate.json'))==CHECK,'bad development roster')
    return dict(version='distractor-visual-fit-v1',motor=prior.FIT,bank_sha=result['coefficients'],
                prior=OLD,training=pixels,slots=by_slot,means=result['means'],anchor=CHECK,
                endpoint=[file_sha(p) for p in source],reader=file_sha(Path(__file__)),
                previous_reader=file_sha(P372/'read372.py'))


def lock():
    p = spec()
    need(enc(p)==enc(read(HERE/'training.json')),'changed development manifest')
    return p


def enroll(row):
    p = lock()
    profile = read(PREV/'gate.json')
    profile['code'] = p['endpoint']
    need(enc(row)==enc(profile),'changed 8B profile or black checks')
    return pin(row)


def motor(data,result):
    need(sha(data)==result['coefficients'] and prior.FIT==pin(result),'different motor fit')
    parts = []
    for b in range(2):
        for slot in range(16):
            raw = f.select(data,slot,b)
            need(sha(raw)==result['heads'][slot*3+b]['proposal'],'wrong bank')
            parts.append(raw)
    return struct.pack('<2d',*result['means'])+b''.join(parts)


def development_image(base,folder,i,expected):
    need(type(i) is int and i in f.TRAIN and expected==env.front(i),'not a development image')
    if i<72:
        src = base/('MOR-369-fit-'+OLD[:12])/str(i)
        need(read(src/'issued.spent')==[OLD,i,expected],'wrong source stamp')
        raw = (src/'train.rgb').read_bytes()
    else:
        import mujoco as mj
        save(folder/'issued.spent',[i,expected])
        with env.scene(folder,i,0) as (m,_,_,obs),mj.Renderer(m.m,height=256,width=256) as r:
            need(f.eef(obs)==prior.fit()['x_um'][f.TRAIN.index(i)],'calibration drift')
            raw = env.capture(r,m,i)
    need(len(raw)==policy.prev.SIZE and sha(raw)==expected,'image integrity mismatch')
    return raw


def directory(base,p):
    return base/('MOR-374-fit-'+pin(p)[:12])


def fit(base):
    p = lock()
    need(base.is_dir() and not base.is_relative_to(ROOT) and not (HERE/'fit.json').exists(),'closed')
    folder = directory(base,p)
    folder.mkdir(exist_ok=False)
    save(folder/'reserved.json',p)
    env.initialize(folder)
    import numpy as np
    result = prior.fit()
    bank = motor(prior.bank(base,result),result)
    images = {}
    for i,expected in p['training']:
        unit = folder/str(i)
        unit.mkdir()
        data = development_image(base,unit,i,expected)
        images[i] = policy.prev.features(data)
        with (unit/'frame.rgb').open('xb') as dst:
            dst.write(data)
        gc.collect()
        print('verified development image',i,flush=True)
    templates = np.array([[np.mean([images[i] for i in g],axis=0,dtype=np.float64) for g in layer]
                          for layer in p['slots']],dtype='<f8')
    need(templates.shape==(2,16,12288) and np.isfinite(templates).all(),'bad visual fit')
    hashes = [sha(row.tobytes()) for layer in templates for row in layer]
    need(len(set(hashes))==32,'degenerate embeddings')
    for name,raw in [('motor',bank),('visual',templates.tobytes())]:
        with (folder/(name+'.bin')).open('xb') as dst:
            dst.write(raw)
    fitted = dict(training=pin(p),motor=sha(bank),visual=sha(templates.tobytes()),centroids=hashes)
    need(p==lock(),'changed training')
    save(folder/'complete.json',fitted)
    save(HERE/'fit.json',fitted)
    print('fitted',pin(fitted))


def inspect(base=None):
    p,result = lock(),read(HERE/'fit.json')
    need(result['training']==pin(p) and len(result['centroids'])==len(set(result['centroids']))==32 and
         all(valid(h) for h in [*result['centroids'],result['motor'],result['visual']]),'fit drift')
    if base is not None:
        path = directory(base,p)
        bank = (path/'motor.bin').read_bytes()
        visual = (path/'visual.bin').read_bytes()
        need(enc(read(path/'complete.json'))==enc(result) and read(path/'reserved.json')==p and
             bank==motor(prior.bank(base,prior.fit()),prior.fit()) and sha(bank)==result['motor'] and
             sha(visual)==result['visual'] and len(visual)==32*12288*8 and
             [sha(visual[j*98304:(j+1)*98304]) for j in range(32)]==result['centroids'],'private fit drift')
        for i,h in p['training']:
            need(sha((path/str(i)/'frame.rgb').read_bytes())==h,'bad training image')
        return path,bank
    return result


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--freeze',action='store_true')
    mode.add_argument('--fit',type=Path)
    mode.add_argument('--check',type=Path)
    args = cli.parse_args()
    if args.freeze:
        save(HERE/'training.json',spec())
        print('training',pin(lock()))
    elif args.fit:
        fit(args.fit.resolve())
    elif args.check:
        inspect(args.check.resolve())
        print('checked private materials',pin(inspect()))
    else:
        print('fit',pin(inspect()),'gate',enroll(read(HERE/'gate.json')))
