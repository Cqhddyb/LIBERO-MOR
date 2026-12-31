"""Register and verify independent 16-tick development prefixes, never terminal outcomes."""
import argparse
from collections import Counter
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
REF = HERE.parent/'codex-378-rua-midreach-relocation'
sys.path[:0] = [str(REF),str(ROOT/'scripts')]
import read378 as ref
from read378 import encode, need, pin, read, save, sha, valid, prior, LIMIT
import vla_diag_atlas_depth_alignment as scene

VERSION = 'midreach-exposure-prefix-v1'
INDICES = (*range(8,16),*range(80,88))
PILOT = (8,86)
PHASES = dict(pilot=PILOT,tail=tuple(i for i in INDICES if i not in PILOT))
ROLE_TARGETS = (('butter','chocolate_pudding'),('akita_black_bowl','cream_cheese'))
PARENT = '7cc3efd2dbd1ba920d020ba8a8536dc211a62dac1fa5cacf30a8fbe404e87c8c'
N = 16


def generate(i,j):
    need(type(i) is int and i in INDICES,'outside development layouts')
    job,text = scene.generate(i,j)
    need(job['items'][j] in ROLE_TARGETS[j] and job['items'][2]==scene.atlas.BYSTANDER,'exposure drift')
    job.update(seed=381000+i)
    del job['request']
    job['request'] = pin([VERSION,job,N,LIMIT])
    return job,text


def direction(i):
    """Use only the sign convention of the evaluator. No reference reset is loaded."""
    d,_ = generate(i,0)
    y = [d['zones_mm']['slot_'+item][1] for item in d['items']]
    need(abs(y[0])==125 and y[0]==-y[1] and y[2]==0,'unregistered lanes')
    return 0 if y[0]<0 else 3


def group(i):
    a,b = [generate(i,j)[0] for j in (0,1)]
    need(a['semantic']==b['semantic'][::-1] and a['graph']==b['graph'],'different pair')
    reqs = [a['request'],b['request']]
    arms = [dict(role=j,event=e,key=pin([VERSION,reqs,j,e])) for j in (0,1) for e in ref.task.EVENTS]
    return dict(index=i,requests=reqs,graph=a['graph'],seed=a['seed'],arms=arms)


def plan():
    need(ref.lock()==PARENT,'changed parent protocol')
    groups = [group(i) for i in INDICES]
    old = [g for d in (prior.PREV,prior.HERE,REF) for g in read(d/'plan.json')['groups']]
    def keys(group):
        return [*group['requests'],*(group['keys'] if 'keys' in group else [a['key'] for a in group['arms']])]
    now = {k for g in groups for k in keys(g)}
    need(len(now)==128 and not now.intersection(k for g in old for k in keys(g)) and
         len({g['seed'] for g in groups})==16 and not {g['seed'] for g in groups}&{g['seed'] for g in old} and
         len({g['graph'] for g in groups})==4 and not {g['graph'] for g in groups}&
         {ref.group(i)['graph'] for i in ref.task.INDICES}, 'duplicate request, graph or state')
    files = (Path(__file__),HERE/'run381.py',HERE/'pixels381.py')
    return dict(version=VERSION,profile=PARENT,groups=groups,phases={k:list(v) for k,v in PHASES.items()},
                steps=N,hz=20,wall_ns=LIMIT,captures=[12,16],offset_um=90000,role_targets=[list(v) for v in ROLE_TARGETS],
                sources={p.relative_to(ROOT).as_posix():sha(p.read_bytes().replace(b'\r\n',b'\n')) for p in files})


def lock():
    spec = plan()
    need(encode(spec)==encode(read(HERE/'plan.json')),'changed development registration')
    return pin(spec)


def check_arm(row,arm,i,start):
    need(set(row)=={'key','motion','images','capture_ns','wall_ns','replay_ns','replayed'} and
         row['key']==arm['key'] and all(type(row[k]) is int and 0<row[k]<LIMIT for k in ('wall_ns','replay_ns')),
         'wrong trial or wall clock')
    m = row['motion']
    need(set(m)=={'key','start','states','signals','commands','raw','first12','event_pre','event_post',
                  'offset_um','sim_us'} and m['key']==row['key'] and m['start']==pin(start) and
         m['sim_us']==800000 and type(m['sim_us']) is int and row['replayed']==pin(m) and
         all(valid(m[k]) for k in ('commands','states','raw','first12','event_pre','event_post')) and
         encode(m['offset_um'])==encode(ref.task.shift(direction(i),arm['event'])) and
         (m['event_pre']==m['event_post'])==(arm['event']=='sham'), 'wrong or unverified motion')
    sig = m['signals']
    need(type(sig) is list and len(sig)==16 and all(type(r) is list and len(r)==16 and
         all(type(v) is int for v in r) and r[12:15]==[0,0,7] and 0<=r[15]<4 and
         all(0<=r[k]<=180000 for k in (3,7,11)) and max(map(abs,r))<10000000 for r in sig),
         'contact, malformed row or lost surface')
    need(all(abs(sig[12][4*j+1]-sig[11][4*j+1]-dy)<=1000 for j,dy in enumerate(m['offset_um'])),
         'missing or wrong lateral jump')
    need(type(row['images']) is list and len(row['images'])==2 and
         all(valid(v) for v in row['images']) and type(row['capture_ns']) is list and len(row['capture_ns'])==2
         and all(type(v) is int and v>0 for v in row['capture_ns']) and sum(row['capture_ns'])<row['wall_ns'],
         'wrong images or wait')
    return pin([m['first12'],m['event_pre'],sig[:12],row['images'][0]])


def assess(doc,i,seal):
    need(set(doc)=={'index','screens','arms','plan'} and doc['plan']==seal and doc['index']==i and
         type(doc['index']) is int,'wrong cohort')
    bad = prior.screen(doc['screens'])
    need(type(doc['arms']) is list and len(doc['arms'])==(0 if bad else 6),'unpaired prefix')
    if not bad:
        for j in (0,1):
            pairs = list(zip(doc['arms'],group(i)['arms'],strict=True))[3*j:3*j+3]
            need(len({check_arm(r,a,i,doc['screens'][0]['start']) for r,a in pairs})==1,'changed prefix')
    return dict(index=i,excluded=bad,examples=len(doc['arms']))


def summary(docs,ids,seal):
    need(len(docs)==len(set(ids))==len(ids) and len({d['screens'][0]['start']['reset'] for d in docs})==len(ids),
         'missing or duplicate reset')
    rows = [assess(d,i,seal) for d,i in zip(docs,ids,strict=True)]
    items = [d['index'] for d in docs if d['arms']]
    images = [row['images'] for d in docs for row in d['arms']]
    distinct = len({pin(v) for v in images})
    banks = [dict(Counter(generate(i,j)[0]['items'][j] for i in items for _ in range(3))) for j in (0,1)]
    return dict(plan=seal,records=pin(docs),rows=rows,admitted=items,examples=len(images),counts=banks,distinct_pairs=distinct,
                gate=len(items)==len(ids))


@lru_cache(None)
def verify(phase):
    doc = read(HERE/(phase+'.json.gz'))
    need(set(doc)=={'records','summary'} and encode(doc['summary'])==
         encode(summary(doc['records'],PHASES[phase],lock())),'changed development evidence')
    return doc


def permit(phase):
    pilot = verify('pilot') if phase=='tail' else None
    need(not pilot or pilot['summary']['gate'],'pilot did not pass')
    return dict(plan=lock(),phase=phase,pilot=pin(pilot) if pilot else None,groups=[group(i) for i in PHASES[phase]])


def collect():
    permit('tail')
    docs = sorted([r for p in PHASES for r in verify(p)['records']],key=lambda d:d['index'])
    return docs,summary(docs,INDICES,lock())


def syntax():
    from importlib.metadata import version
    from runpy import run_path
    from tempfile import TemporaryDirectory
    need(all(version(k)==v for k,v in prior.STACK.items()),'parser drift')
    parse = run_path(str(prior.parent.PARSER))['robosuite_parse_problem']
    marks = set()
    with TemporaryDirectory() as tmp:
        for i in INDICES:
            for j in (0,1):
                job,text = generate(i,j)
                path = Path(tmp)/(job['bddl']+'.bddl')
                path.write_bytes(text.encode())
                prior.check_spec(job,parse(str(path)))
                marks.add(job['bddl'])
    need(len(marks)==32 and not {'mujoco','robosuite','torch'}&set(sys.modules),'unexpected parser')
    print('syntax',len(marks),pin(sorted(marks)))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--freeze',action='store_true')
    mode.add_argument('--syntax',action='store_true')
    mode.add_argument('--release',choices=PHASES)
    mode.add_argument('--verify',choices=PHASES)
    mode.add_argument('--collect',action='store_true')
    args = cli.parse_args()
    if args.syntax:
        syntax()
    elif args.release:
        need(not (HERE/(args.release+'.json.gz')).exists() and not (HERE/'tail.json.gz').exists(),'closed')
        order = permit(args.release)
        save(HERE/'release.json',order)
        print('release',pin(order))
    elif args.verify or args.collect:
        obj = collect()[1] if args.collect else verify(args.verify)['summary']
        print('summary',pin(obj),{k:v for k,v in obj.items() if k!='rows'})
        if args.verify:
            print('phase',pin(verify(args.verify)))
    else:
        if args.freeze:
            save(HERE/'plan.json',plan())
        print('plan',lock())
