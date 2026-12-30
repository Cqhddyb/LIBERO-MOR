"""Freeze the image-only fit before collecting evaluation inputs. No policy trials."""
import argparse
from contextlib import contextmanager
from functools import lru_cache
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent/'codex-338-rua-crossed-handback')]
import vision339 as vision
import start338 as prior
import select338 as roster
from select338 import (pin, encode, require, valid, save, read, digest, reset, paths,
                       oc, atlas, scene, TAGS, ROOT, DATA)

SCHEMA = 'atlas-front-choice-v1'
TRAIN = ('140','142','240','242','260','262')
TEST = 'living--alphabet_soup--cream_cheese'


@lru_cache(maxsize=1)
def schedule():
    prior.profile()
    good = [r['triple'] for r in roster.screen()['candidates'] if not r['excluded']]
    a,b,c = next(x for x in good if x[:2] == [0,1] and x[2] != 2)
    pairs = sorted({(i,k) for i,_,k in good if not {i,k} & {a,c}})
    require(scene(a,c).id == TEST and pairs == [(1,4),(2,4),(2,6)], 'split changed')
    base = {k:roster.load(k,roster.SOURCES[k]) for k in ('reset','census')}
    history = {r['start_id']:r['branches'] for r in base['reset']['rows']+base['census']['new_pairs']}
    jobs = {}
    for x,y in [*pairs,(a,c)]:
        train = x != a
        s = scene(x,y)
        for i in (0,2):
            start = s.start(i)
            old = history[start['start_id']]
            require(roster.eligible(old), 'not a stable source')
            for goal in ('ap',) if train else ('ap','ar'):
                key = f'{x}{y}{i}' if train else str(i)+goal[1]
                meta, text = s.compile(i,goal)
                require(sha256(text.encode()).hexdigest() == meta['bddl_sha256'], 'generated file changed')
                jobs[key] = dict(scene=s.id, layout=i, goal=goal, seed=meta['seed'], request=meta['request_id'],
                                 bddl=meta['bddl_sha256'], state=old[0])
    require(tuple(jobs) == TRAIN+TAGS and len({j['seed'] for j in jobs.values()}) == 8 and
            len({j['request'] for j in jobs.values()}) == 10, 'duplicate or missing request')
    return jobs


def plan():
    reset.sources()
    modules = (vision,prior,roster,reset,paths,roster.base)
    files = [Path(m.__file__) for m in modules]+[Path(__file__)]
    return dict(schema=SCHEMA, protocol=prior.profile(), schedule=schedule(),
                code={f.name:digest(f) for f in files})


@contextmanager
def handover(work, tag):
    job = schedule()[tag]
    settings = paths.environment(work)
    require(all(os.environ.get(k)==settings[k] for k in (*reset.SETTINGS,'NUMBA_CACHE_DIR','MPLCONFIGDIR')) and
            all(k not in os.environ for k in ('PYOPENGL_PLATFORM','MUJOCO_EGL_DEVICE_ID','ATLAS_POLICY_DEVICE')) and
            sys.platform=='win32' and sys.version.split()[0]==reset.PROFILE['python'] and
            sys.flags.isolated and sys.flags.dont_write_bytecode, 'acquisition runtime')
    reset.sources()
    sys.path[:0] = [str(DATA), str(ROOT)]
    import native_reset as native
    s = native.bank.SCENES[job['scene']]
    meta, text = s.compile(job['layout'],job['goal'])
    require(meta['request_id']==job['request'] and meta['seed']==job['seed'] and
            sha256(text.encode()).hexdigest()==job['bddl'], 'unregistered request')
    require(native.configure(work) == reset.STACK, 'changed dependencies')
    import mujoco
    import robosuite
    require(not robosuite.macros.MUJOCO_GPU_RENDERING, 'unexpected EGL')
    path = work/'generated.bddl'
    with path.open('xb') as out:
        out.write(text.encode())
    env = native.engine(path, meta['seed'])
    try:
        state = native.observe(env, s, meta['seed'])
        checks = dict(stable=native.passed(state), state_equal=reset.state_digest(env)==state['end'],
                      predicates=env.env.parsed_problem['goal_state']==meta['predicates'],
                      historical=encode(state)==encode(job['state']))
        save(work/'checks.json',dict(checks=checks,state=state))
        require(all(checks.values()), 'handover failed: '+str([k for k,v in checks.items() if not v]))
        with mujoco.Renderer(env.sim.model._model, height=256, width=256) as renderer:
            shots, packets = [], []
            for _ in range(2):
                fresh, stats = reset.capture(renderer,env,env.env._get_observations())
                shots.append(stats)
                packets.append(oc.observe(meta['instruction'],fresh))
                require(reset.state_digest(env)==state['end'], 'read changed state')
            require(packets[0]==packets[1] and any((work/'numba').rglob('*.nbi')), 'packet drift or missing JIT')
            row = dict(reset=state,captures=shots,packet=packets[0].digest(),end_after=state['end'])
            reset.validate(row)
            yield row, env, renderer, fresh, packets[0].front
    finally:
        env.close()


def validate_row(tag, row):
    reset.validate(row)
    require(encode(row['reset'])==encode(schedule()[tag]['state']), 'not the fixed start')
    return row['captures'][0]['agentview']['rgb']


def checked_rgb(work, row, tag):
    raw = (work/'front.rgb').read_bytes()
    require(len(raw)==196608 and sha256(raw).hexdigest()==validate_row(tag,row), 'unbound image')
    return raw


def fit(folder):
    registration = plan()
    require(encode(read(folder/'reserved.json'))==encode(registration), 'different reservation')
    rows, examples = {}, []
    for tag in TRAIN:
        row = rows[tag] = read(folder/tag/'start.json')
        examples.append((checked_rgb(folder/tag,row,tag), tag[-1]=='2'))
    learner = vision.Centers(examples)
    held = {}
    for i in range(0,len(examples),2):
        without = vision.Centers(examples[:i]+examples[i+2:])
        for j in (i,i+1):
            held[TRAIN[j]] = without.distances(examples[j][0])
    return learner, dict(plan=pin(registration), starts=rows, model=learner.fingerprint(),
                         leave_one_pair_out=held)


def verify(doc, seal):
    require(valid(seal) and pin(doc)==seal and set(doc)=={'plan','starts','model','leave_one_pair_out'} and
            doc['plan']==pin(plan()) and valid(doc['model']), 'invalid fit')
    rows, held = doc['starts'], doc['leave_one_pair_out']
    require(set(rows)==set(held)==set(TRAIN) and len({validate_row(t,rows[t]) for t in TRAIN})==6,
            'coverage or duplicate front')
    for d in held.values():
        require(type(d) is list and len(d)==2 and all(type(v) is int and 0<=v<=(2*256*255)**2*768 for v in d),
                'invalid distances')
    hits = sum((d[1]<d[0])==(t[-1]=='2') for t,d in held.items())
    return dict(training=6, pairs=3, leave_one_pair_hits=hits, model=doc['model'], seal=seal, task_score=None)


def run(folder, spec):
    require(not folder.exists(), 'used root')
    for tag in TRAIN:
        paths.environment(folder/tag)
    folder.mkdir(mode=0o700, exist_ok=False)
    save(folder/'reserved.json',spec)
    for tag in TRAIN:
        with (folder/(tag+'.log')).open('xb') as log:
            subprocess.run([sys.executable,'-B','-I',str(HERE/'train339.py'),'--child',str(folder/tag),
                            '--pin',pin(spec)], env=paths.environment(folder/tag),
                           stdout=log, stderr=subprocess.STDOUT, timeout=240, check=True)
        print('closed', tag, flush=True)
    _, doc = fit(folder)
    print(verify(doc,pin(doc)),flush=True)
    save(folder/'fit.json',doc)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check',type=Path)
    mode.add_argument('--train',type=Path)
    mode.add_argument('--child',type=Path,help=argparse.SUPPRESS)
    mode.add_argument('--verify',type=Path)
    cli.add_argument('--pin')
    args = cli.parse_args()
    spec = plan()
    if args.check:
        require(not args.check.exists(), 'not fresh')
        for t in TRAIN:
            paths.environment(args.check.resolve()/t)
        print(pin(spec), [(k,j['seed']) for k,j in schedule().items()])
    elif args.verify:
        print(verify(read(args.verify),args.pin))
    else:
        require(pin(spec)==args.pin and sys.flags.isolated and sys.flags.dont_write_bytecode and
                sys.platform=='win32' and sys.version.split()[0]==reset.PROFILE['python'], 'not registered')
        if args.child:
            work = args.child.resolve()
            require(work.name in TRAIN and encode(read(work.parent/'reserved.json'))==encode(spec), 'not issued')
            work.mkdir(exist_ok=False)
            with handover(work,work.name) as (row,_,_,_,rgb):
                with (work/'front.rgb').open('xb') as f:
                    f.write(rgb)
                save(work/'start.json',row)
        else:
            run(args.train.resolve(),spec)
