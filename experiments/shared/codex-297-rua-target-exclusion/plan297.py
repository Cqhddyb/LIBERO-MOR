"""Two disjoint supervision streams, the same depth inputs and fresh physical starts."""
from itertools import combinations
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PARENT = HERE.parent/'codex-031-atlas'
SCRIPTS = HERE.parents[2]/'scripts'
sys.path[:0] = [str(PARENT),str(SCRIPTS)]
from bank_audit import bank, sha, encode, need

VERSION = 'atlas-rua-exclusion-v1'
ROOMS = ('kitchen','study')
GROUPS = {'X':('butter','milk'), 'Y':('chocolate_pudding','akita_black_bowl')}

SIDES = ('negative','positive')
STACK = dict(bddl='1.0.1',mujoco='3.4.0',numpy='1.24.3',robosuite='1.4.1')


def pin(x):
    return sha(encode(x))


def write(path,data):
    with path.open('xb') as f:
        f.write(encode(data)+b'\n')


def read(path):
    raw = path.read_bytes().replace(b'\r\n',b'\n')
    doc = json.loads(raw)
    need(encode(doc)+b'\n'==raw,'not canonical')
    return doc


def group(n):
    k, = [k for k,names in GROUPS.items() if n in names]
    return k


def scene(job):
    return bank.SCENES[job['scene']]


def pair(job):
    return scene(job).objects[:2]


def words(name):
    return 'put the '+bank.label(name)+' in the wooden tray'


def roster():
    names = tuple(n for n in bank.TARGETS if any(n in g for g in GROUPS.values()))
    need(names==('butter','chocolate_pudding','milk','akita_black_bowl'),'generator order')
    screened = (PARENT/'sightlines.json').read_bytes().replace(b'\r\n',b'\n')
    need(sha(screened)=='11df41c2eb6cf99d16225da8e29eeaa61a6c4bc6cbd6579fce5fabf9f63da41d','wrong layout screen')
    index = json.loads(screened)['summary']['screened_indices']
    out = []
    for batch in range(3):
        for j,room in enumerate(ROOMS):
            for k,(a,b) in enumerate(combinations(names,2)):
                if not batch and group(a)==group(b):
                    continue
                s = bank.Scene(room,a,b)
                for layout in range(2):
                    seed = 1300000000+10000*batch+1000*j+10*k+layout
                    m,text = s.compile(layout,'ap-br')  # same neutral host file for either delegation
                    need(layout in index[s.id] and seed!=m['seed'] and s.objects[3]=='wooden_tray','unapproved design')
                    need(all(s.detail(c+'r')['instruction']==words(n) for c,n in zip('ab',(a,b))),'language')
                    d = dict(scene=s.id,layout=layout,batch=batch,seed=seed,host=sha(text.encode()))
                    out.append(dict(**d,key=pin([VERSION,d])))
    need(len(out)==len({j['key'] for j in out})==len({j['seed'] for j in out})==64,'collision')
    need(not {j['seed'] for j in out} & {s.start(i)['seed'] for s in bank.SCENES.values() for i in range(5)},'legacy seed')
    need(len({(j['host'],j['seed'],words(n)) for j in out for n in pair(j)})==128,'repeated input request')
    return out


def subset(name):
    jobs = roster()
    return {'pilot':jobs[:1], 'train_rest':jobs[1:16], 'train':jobs[:16], 'test':jobs[16:],
            'test_pilot':jobs[16:17], 'test_rest':jobs[17:]}[name]


def plan():
    jobs = roster()
    return dict(version=VERSION,groups=GROUPS,stack=STACK,orders={k:pin(subset(k)) for k in
                ('pilot','train_rest','train','test_pilot','test_rest','test')},
                starts=len(jobs),mixed=sum(group(a)!=group(b) for a,b in map(pair,jobs)),
                instruction_pairs=len(jobs),sensor='agentview-ray-m-f32le-96-v1',hz=20,ticks=280,order=pin(jobs))


if __name__=='__main__':
    print(encode(plan()).decode())
