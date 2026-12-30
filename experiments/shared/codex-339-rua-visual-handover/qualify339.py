"""Keep test resets separate from training. Never turn a visual prediction into an admission gate."""
import argparse
from functools import lru_cache
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import train339 as train
from train339 import (valid, read, pin, require, encode, save, vision, schedule, prior,
                      reset, roster, digest, paths, TRAIN, TAGS, TEST)

FIT = 'be0e3f869ec0b9fd470c20579e8912df7435d5c608b952eb9475678aaa3b3142'


@lru_cache(maxsize=1)
def frozen():
    doc = read(HERE/'fit.json')
    train.verify(doc,FIT)
    return doc


def plan():
    return dict(fit=FIT, model=frozen()['model'], code=digest(Path(__file__)), order=list(TAGS))


def learner(source):
    model, doc = train.fit(source)
    require(pin(doc)==FIT and encode(doc)==encode(frozen()), 'training commitment')
    return model


def readout(scores):
    require(set(scores)==set(TAGS), 'test coverage')
    routes = {}
    for tag in TAGS:
        d = scores[tag]
        require(type(d) is list and len(d)==2 and all(type(x) is int and 0<=x<=(3*256*255)**2*768 for x in d),
                'invalid test distances')
        require(d==scores[tag[0]+'p'], 'prediction depends on wording')
        routes[tag] = vision.route('a'+tag[1], d[1]<d[0])
    return routes


def verify(doc, seal):
    require(valid(seal) and pin(doc)==seal and set(doc)=={'plan','starts','distances'} and
            doc['plan']==pin(plan()) and set(doc['starts'])==set(TAGS), 'wrong test handover')
    seen = {train.validate_row(t,r) for t,r in frozen()['starts'].items()}
    front = {k:train.validate_row(k,r) for k,r in doc['starts'].items()}
    require(not set(front.values()) & seen and len(set(front.values()))==2, 'train/test overlap or missing contrast')
    for i in '02':
        a,b = (doc['starts'][i+g] for g in 'pr')
        require(all(encode(a[k])==encode(b[k]) for k in ('reset','captures','end_after')) and
                a['packet']!=b['packet'], 'not paired')
    routes = readout(doc['distances'])
    swaps = [i for i in '02' if routes[i+'p']=='ar']
    return dict(seal=seal, starts=2, layout_correct=int('0' not in swaps)+int('2' in swaps),
                routes=routes, front_exchanged={t:routes[('2' if t[0]=='0' else '0')+t[1]] for t in TAGS},
                no_front={t:'a'+t[1] for t in TAGS}, task_score=None)


def qualify(folder, source, spec):
    model = learner(source)
    require(not folder.exists(), 'not a new study')
    for t in TAGS:
        paths.environment(folder/t)
    folder.mkdir(exist_ok=False)
    save(folder/'reserved.json',spec)
    doc = dict(plan=pin(spec),starts={},distances={})
    for t in TAGS:
        work = folder/t
        with (folder/(t+'.log')).open('xb') as log:
            subprocess.run([sys.executable,'-B','-I',str(HERE/'qualify339.py'),'--child',str(work),'--pin',pin(spec)],
                           env=paths.environment(work),stdout=log,stderr=subprocess.STDOUT,check=True,timeout=240)
        row = doc['starts'][t] = read(work/'start.json')
        doc['distances'][t] = model.distances(train.checked_rgb(work,row,t))
        print('closed',t,flush=True)
    stats = verify(doc,pin(doc))
    save(folder/'starts.json',doc)
    print(stats,flush=True)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_mutually_exclusive_group(required=True)
    modes.add_argument('--check',type=Path)
    modes.add_argument('--qualify',type=Path)
    modes.add_argument('--child',type=Path,help=argparse.SUPPRESS)
    modes.add_argument('--verify',type=Path)
    cli.add_argument('--training',type=Path)
    cli.add_argument('--pin')
    args = cli.parse_args()
    spec = plan()
    if args.check:
        require(not args.check.exists(), 'path exists')
        for t in TAGS:
            paths.environment(args.check.resolve()/t)
        print(pin(spec),learner(args.training).fingerprint())
    elif args.verify:
        print(verify(read(args.verify),args.pin))
    else:
        require(pin(spec)==args.pin and sys.platform=='win32' and sys.flags.dont_write_bytecode and
                sys.flags.isolated and sys.version.split()[0]==reset.PROFILE['python'], 'unregistered test')
        if args.child:
            work = args.child.resolve()
            require(work.name in TAGS and read(work.parent/'reserved.json')==spec, 'not issued')
            work.mkdir(exist_ok=False)
            with train.handover(work,work.name) as (row,_,_,_,front):
                with (work/'front.rgb').open('xb') as fp:
                    fp.write(front)
                save(work/'start.json',row)
        else:
            qualify(args.qualify.resolve(),args.training.resolve(),spec)
