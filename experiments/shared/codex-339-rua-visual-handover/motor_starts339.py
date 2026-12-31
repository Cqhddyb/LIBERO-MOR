"""Freeze the eight counterbalanced handovers. No motion or outcome filtering."""
import argparse
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import gate339 as gate
from gate339 import HERE, motor, read, encode, require, digest, reset, save, load, valid, pin, q, paths

GATE = '1ac10c2b871444235c692b733da6642cee8c5784d9add1512e9d4863c6e5bfdd'
CARD = '7bf3bded22f50caed381450c85be57d4a2d20406a8e8087c4683c72dde9a6c41'
ORDER = tuple(a+'3'+t for a in '12' for t in ('0p','0r','2p','2r'))


@lru_cache(maxsize=1)
def plan():
    require(pin(gate.contract())=='6f080f2a96e4938e4214eab75846bf4d913613692719fffe0e615a35276358f4', 'gate drift')
    proof = gate.verify(load(HERE/'motor-gate-physical.json.gz'),GATE)
    require(pin(proof)==CARD and proof['eligible'] is True and proof['passed']==4 and
            encode(read(HERE/'motor-gate-card.json'))==encode(proof), 'not qualified')
    keys = tuple(k for k,r in motor.design()['requests'].items() if not r['gate'])
    require(keys==ORDER, 'changed crossover roster')
    return dict(schema='visual-motor-transfer-starts-v1', gate=GATE, protocol=gate.PLAN,
                code=digest(Path(__file__)), order=list(ORDER))


def front(tag, row):
    require(tag in ORDER, 'not a comparison input')
    reset.validate(row)
    require(encode(row['reset'])==encode(motor.design()['requests'][tag]['state']), 'historical mismatch')
    return row['captures'][0]['agentview']['rgb']


def verify(doc, seal):
    require(valid(seal) and pin(doc)==seal and set(doc)=={'plan','starts','distances'} and doc['plan']==pin(plan())
            and set(doc['starts'])==set(doc['distances'])==set(ORDER), 'wrong receipt or roster')
    starts = doc['starts']
    previous = list(q.frozen()['starts'].values())+list(gate.live.audit.baseline()['starts'].values())
    seen = {r['captures'][0]['agentview']['rgb'] for r in previous}
    fronts = {front(t,starts[t]) for t in ORDER}
    require(len(fronts)==4 and fronts.isdisjoint(seen), 'nonindependent test input')
    decisions = {}
    for t in ORDER[::2]:
        p,r = starts[t],starts[t[:-1]+'r']
        require(all(encode(p[k])==encode(r[k]) for k in ('reset','captures','end_after')) and
                p['packet']!=r['packet'], 'bad instruction match')
        d = doc['distances'][t]
        require(type(d) is list and len(d)==2 and all(type(x) is int and 0<=x<=(3*256*255)**2*768 for x in d)
                and encode(d)==encode(doc['distances'][t[:-1]+'r']), 'invalid or instruction-dependent image choice')
        decisions[t[:3]] = d[1]<d[0]
    return dict(seal=seal, starts=4, requests=8, exchanged=decisions,
                correct=sum(v==(k[2]=='2') for k,v in decisions.items()), task_score=None)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--verify',type=Path)
    mode.add_argument('--check',type=Path)
    mode.add_argument('--qualify',type=Path)
    mode.add_argument('--child',type=Path,help=argparse.SUPPRESS)
    cli.add_argument('--training',type=Path)
    cli.add_argument('--pin',required=True)
    args = cli.parse_args()
    if args.verify:
        print(verify(read(args.verify),args.pin))
        return
    spec = plan()
    require(args.pin==pin(spec) and sys.platform=='win32' and sys.version.split()[0]==reset.PROFILE['python']
            and sys.flags.isolated and sys.flags.dont_write_bytecode,'unregistered command')
    if args.child:
        work = args.child.resolve()
        tag = work.name
        require(tag in ORDER and not args.training and read(work.parent/'reserved.json')==spec, 'wrong order or scope')
        work.mkdir(exist_ok=False)
        with gate.render(work,motor.design()['requests'][tag]) as (row,_,_,_,pixels):
            require(sha256(pixels).hexdigest()==front(tag,row),'wrong front frame')
            save(work/'start.json',row)
            with (work/'front.rgb').open('xb') as f:
                f.write(pixels)
        return
    root = (args.check or args.qualify).resolve()
    require(args.training and not root.exists(), 'not a new reservation')
    for t in ORDER:
        paths.environment(root/t)
    learner = q.learner(args.training.resolve())
    if args.check:
        print(pin(spec),len(ORDER),learner.fingerprint())
        return
    root.mkdir(mode=0o700,exist_ok=False)
    save(root/'reserved.json',spec)
    doc = dict(plan=pin(spec),starts={},distances={})
    for t in ORDER:
        work = root/t
        with (root/(t+'.log')).open('xb') as log:
            subprocess.run([sys.executable,'-B','-I',str(Path(__file__).resolve()),'--child',str(work),'--pin',pin(spec)],
                           env=paths.environment(work),stdout=log,stderr=subprocess.STDOUT,check=True,timeout=240)
        doc['starts'][t] = row = read(work/'start.json')
        raw = (work/'front.rgb').read_bytes()
        require(sha256(raw).hexdigest()==front(t,row), 'unbound frame')
        doc['distances'][t] = learner.distances(raw)
        print('closed',t,flush=True)
    result = verify(doc,pin(doc))
    save(root/'starts.json',doc)
    print(result,flush=True)


if __name__=='__main__':
    main()
