"""Freeze the inventory crossing first. Only a separate organizer may issue development views."""
import argparse
from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(ROOT/'scripts')]
import vla_diag_rua_carry as carry
from vla_diag_rua_carry import canonical, digest, need, read, save, source, task, valid
from vla_diag_pair_host import sha

CATALOG = '5a53ea1f47c93235c4def2816b7bd179885bd05694b315cb9b9dc17ba7d40d52'
TRAIN = (6,7,8,9,12,13,14,15)
STAGES = {'pilot':(4,11), 'rest':(5,10)}
VERSION = 'carry-surface-pair-split-v1'
ACTORS = ('direct478.py','hybrid478.py')


def label(s):
    x,y = s['screen']['start']['line_um']  # B minus A, not the moving object's position.
    need(abs(y)>200000 and abs(x)<20000, 'ambiguous side')
    return task.PAIRS.index(tuple(s['items'][:2])), int(y<0)


def split(train, test):
    need(len(train)==8 and len(test)==4 and not any(s['room']=='main' for s in [*train,*test]), 'wrong scope')
    for group in (train,test):
        n = len(group)//4
        need(Counter(label(s) for s in group)==Counter({(p,b):n for p in (0,1) for b in (0,1)}) and
             all(label(s)[1]==s['index']%2 for s in group), 'side imbalance')
        need(Counter(tuple(m) for s in group for m in s['meanings']) ==
             Counter({tuple(m):2*n for s in train for m in s['meanings']}), 'different named goals')
    rows = [*train,*test]
    graphs = lambda v:{(s['room'],tuple(sorted(s['items']))) for s in v}
    need(not graphs(train)&graphs(test) and len(graphs(train))==4 and len(graphs(test))==2 and
         {s['room'] for s in test} < {s['room'] for s in train}, 'not a surface x inventory crossing')
    for k in (lambda s:s['index'],lambda s:s['seed'],lambda s:s['screen']['start']['reset'],
              lambda s:s['screen']['rgb']['agentview']):
        need(len({k(s) for s in rows})==12,'duplicated source')
    need(len({j for s in rows for j in s['requests']})==48, 'duplicated instruction identity')
    return dict(training_graphs=len(graphs(train)),test_graphs=len(graphs(test)),common_meanings=8,
                training_starts=8,development_images=8,demos=32,test_starts=4,test_requests=16)


def blueprint(cat):
    need(digest(cat)==CATALOG, 'unexpected carry bank')
    by_id = {s['index']:s for s in cat['starts']}
    train = [by_id[i] for i in TRAIN]
    test = [by_id[i] for part in STAGES.values() for i in part]
    counts = split(train,test)
    doc = {}
    for phase in ('pilot','rest'):
        evidence = carry.ref.ref.read(carry.QUAL/(phase+'.json.gz'))
        need(digest(evidence)==read(carry.QUAL/(phase+'.seal.json'))['evidence'],'wrong original')
        doc.update({g['index']:g for g in evidence['groups'] if g['index'] in TRAIN})
    dev = []
    for s in train:
        i=s['index']
        pair,slot = label(s)
        seed = 478000+i
        key = digest([VERSION, 'front', s['bddl'][0], seed])
        controls = []
        for role,u in enumerate(doc[i]['units'][:4]):
            m = u['motion']
            need(m['start']==digest(s['screen']['start']) and u['replayed']==digest(m), 'bad training support')
            controls.append(dict(role=role,key=m['key'],motion=digest(m),commands=m['commands']))
        dev.append(dict(index=i, pair=pair, slot=slot, bddl=s['bddl'][0], seed=seed, view=key,
                        reset=digest(['world-reset',key]), controls=controls))
    need(not {d['seed'] for d in dev}&{s['seed'] for s in cat['starts']} and
         len({k for d in dev for k in [d['view'],d['reset'],*[c['key'] for c in d['controls']]]})==48,
         'reused seed or training key')
    sources = {f:source(HERE/f) for f in (*ACTORS,'fit478.py','views478.py')}
    return dict(version=VERSION, catalog=CATALOG, host=carry.host_pin(), sources=sources,
                counts=counts, development=dev, test={name:list(group) for name,group in STAGES.items()},
                orientation='sign of A side; negative first',direct_first='pilot',chunk=10,takeover=140)


def check(cat):
    p = blueprint(cat)
    need(canonical(p)==canonical(read(HERE/'training.json')), 'different development procedure')
    return p


def read_tape(store,c):
    f = store/c['key']
    need(f.resolve(strict=True)==f and read(f/'issued.spent')==c['key'], 'unknown demo')
    u = read(f/'verified.json')
    b = (f/'applied.bin').read_bytes()
    need(sha(b)==c['commands']==u['motion']['commands'] and len(b)==7840 and
         c['motion']==digest(u['motion'])==u['replayed'] and u['motion']['key']==c['key'] and
         read(f/'measured.json')=={k:u[k] for k in ('motion','wall_ns')} and
         read(f/'replay.spent')==dict(motion=c['motion'],commands=c['commands']), 'unconfirmed demo')
    return b


def train_actor(p, frames, tapes):
    import numpy as np
    import direct478 as actor
    sets = {(p,s):[] for p in (0,1) for s in (0,1)}
    motions = {(p,s,j):[] for p,s in sets for j in range(4)}
    for d in p['development']:
        a,b = d['pair'],d['slot']
        raw = np.frombuffer(frames[d['view']],np.uint8).reshape(256,256,3)
        sets[a,b].append(actor.feature(raw))
        for c in d['controls']:
            j = c['role']
            need(actor.parse(task.generate(d['index'],j)[0]['instruction'])==(a,j),'actor grammar mismatch')
            t = tapes[c['key']]
            need(sha(t)==c['commands'],'unexpected motor input')
            motions[a,b,j].append(np.frombuffer(t,'<f4').reshape(280,7))
    need(len(frames)==8 and len(tapes)==32 and all(len(x)==2 for x in [*sets.values(),*motions.values()]),
         'unbalanced development set')
    visual = np.stack([np.add(*group) for group in sets.values()]).astype('<i4').reshape(actor.VISUAL)
    heads = np.stack([np.mean(group,axis=0,dtype=np.float64) for group in motions.values()]).astype('<f4').reshape(actor.MOTORS)
    data = visual.tobytes()+heads.tobytes()
    actor.unpack(data)
    ids = [sha(heads[k].tobytes()) for k in motions]
    centroids = [sha(visual[k].tobytes()) for k in sets]
    need(len(set(ids))==16 and len(set(centroids))==4 and not set(ids)&{sha(x) for x in tapes.values()},
         'aliased heads, templates or verbatim replay')
    return data, dict(training=digest(p),config=sha(data),heads=ids,templates=centroids)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--freeze',action='store_true')
    args = parser.parse_args()
    cat = carry.catalog()
    if args.freeze:
        save(HERE/'training.json',blueprint(cat))
    frozen = check(cat)
    print('training',digest(frozen),frozen['counts'])
