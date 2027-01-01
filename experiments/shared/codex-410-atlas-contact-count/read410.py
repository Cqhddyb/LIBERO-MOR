"""Read or commission matched counted-contact quartets. No model inputs or original tasks."""
import argparse
import gzip
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PREV = HERE.parent/'codex-367-atlas-depth-alignment'
sys.path[:0] = [str(ROOT/'scripts'),str(PREV)]
import vla_diag_atlas_contact_count as task
import plan367 as parent
from plan367 import STACK,VIEWS,encode,need,pin,read,save,valid

BASE = '862c58b1c0251abb4a28585b81af4d7616afd08d97f424ac15e3d470c54a0a46'
ARMS = ('a-one','a-two','b-one','b-two','idle')
PILOT = (0,7,9,14)
PHASES = dict(pilot=PILOT,tail=tuple(i for i in range(16) if i not in PILOT))
IDLE = sha256(struct.pack('<7f',0,0,0,0,0,0,-1)*280).hexdigest()


def sha(data):
    return sha256(data).hexdigest()


def group(i):
    entries = [task.generate(i,j) for j in range(4)]
    first = entries[0][0]
    texts = [text.replace(job['instruction'],'INSTRUCTION') for job,text in entries]
    need(len(set(texts))==1 and len({job['instruction'] for job,_ in entries})==4, 'not text-only')
    requests = [job['request'] for job,_ in entries]
    return dict(index=i,seed=first['seed'],graph=[first['room'],*sorted(first['items'])],requests=requests,
                keys=[pin([task.VERSION,requests,'privileged-z-step-v1',a]) for a in ARMS])


def plan():
    need(parent.locked()==BASE, 'changed simulator stack')
    groups = [group(i) for i in range(len(task.STARTS))]
    need(len(groups)==len({g['seed'] for g in groups})==16 and len({tuple(g['graph']) for g in groups})==8 and
         len({v for g in groups for v in g['requests']+g['keys']})==144,'task or controller alias')
    files = [Path(__file__),HERE/'run410.py',Path(task.__file__)]
    return dict(version=task.VERSION,base=BASE,arms=list(ARMS),groups=groups,
                phases={k:list(v) for k,v in PHASES.items()},ticks=task.TICKS,hz=20,wall_ns=task.WALL_NS,
                stack=STACK,views=list(VIEWS),sources={f.name:sha(f.read_bytes().replace(b'\r\n',b'\n')) for f in files})


def lock():
    doc = plan()
    need(encode(read(HERE/'plan.json'))==encode(doc),'plan drift')
    return pin(doc)


def check_spec(job,spec):
    stem,table,kind,_ = task.atlas.ARENAS[job['room']]
    names = job['items']
    need(spec['problem_name']==f'libero_{stem}_manipulation' and spec['fixtures']=={kind:[table]} and
         spec['objects']=={n:[n+'_1'] for n in names} and len(spec['regions'])==6 and
         spec['obj_of_interest']==[n+'_1' for n in names] and ' '.join(spec['language_instruction'])==job['instruction']
         and spec['initial_state']==[['on',n+'_1',table+'_slot_'+n] for n in names] and
         spec['goal_state']==job['atoms'], 'BDDL parse changed')
    for name,(x,y,w) in job['zones_mm'].items():
        cell = spec['regions'][table+'_'+name]
        need(cell['target']==table and cell['ranges']==[[(x-w)/1000,(y-w)/1000,(x+w)/1000,(y+w)/1000]],'zone drift')


def syntax():
    from tempfile import TemporaryDirectory
    from runpy import run_path
    import vla_diag_atlas_panel_census as inventory
    book,card = inventory.load()
    need(pin(card)=='588f63be1c3e37fcfe0efa414671316b82ddccb725c405bb69dab5521615d7ab','different census')
    old = book['rows']
    groups = plan()['groups']
    need(not {r['request'] for r in old}&{v for g in groups for v in g['requests']} and
         not {tuple(r['items']) for r in old}&{tuple(g['graph'][1:]) for g in groups} and
         not {r['seed'] for r in old}&{g['seed'] for g in groups},'overlap with earlier inputs')
    need(all(version(k)==v for k,v in STACK.items()),'different parser stack')
    parse = run_path(str(parent.PARSER))['robosuite_parse_problem']
    meanings = set()
    with TemporaryDirectory() as folder:
        for i in range(16):
            for j in range(4):
                job,text = task.generate(i,j)
                path = Path(folder)/(job['bddl']+'.bddl')
                with path.open('xb') as out:
                    out.write(text.encode())
                check_spec(job,parse(str(path)))
                meanings.add(tuple(job['semantic']))
    need(len(meanings)==8 and not {'libero','robosuite','mujoco','torch'}&set(sys.modules),'unexpected import')
    print('verified 64 BDDL, eight design graphs, eight meanings, no census overlap')


def screen(pics):
    need(len(pics)==4 and len({pin(p) for p in pics})==1, 'unmatched physical reset or RGB')
    one = pics[0]
    s = one['start']
    need(set(one)=={'start','rgb','mask','pixels'} and set(one['rgb'])==set(VIEWS) and
         len(set(one['rgb'].values()))==2 and all(valid(v) for v in [*one['rgb'].values(),one['mask'],s['reset'],s['end']])
         and len(one['pixels'])==3 and all(type(n) is int and n>=0 for n in one['pixels']) and sum(one['pixels'])<=65536
         and all(type(s[k]) is bool for k in ('contact','initial_zone','surface')) and
         all(type(s[k]) is int and s[k]>=0 for k in ('shift_um','angle_mdeg')), 'bad screen')
    return [k for k,bad in [('visibility',min(one['pixels'][:2])<12),('support',not s['surface']),
                            ('reset_contact',s['contact']),('shift',s['shift_um']>5000),('rotation',s['angle_mdeg']>5000)] if bad]


def recount_arm(r,key,start,arm):
    m = r['motion']
    need(set(r)=={'key','wall_ns','motion','replayed','replay_ns'} and
         all(type(r[k]) is int and 0<r[k]<task.WALL_NS for k in ('wall_ns','replay_ns')) and
         set(m)=={'states','raw','commands','key','signals','start','sim_us'} and m['start']==pin(start) and
         r['key']==m['key']==key and m['sim_us']==14000000 and r['replayed']==pin(m) and
         all(valid(m[k]) for k in ('states','raw','commands')) and (m['commands']==IDLE)==(arm=='idle'), 'replay mismatch')
    return [task.score(m['signals'],j) for j in range(4)]


def assess(doc,i,seal):
    need(set(doc)=={'plan','index','screens','arms'} and doc['plan']==seal and doc['index']==i,'wrong start')
    failed = screen(doc['screens'])
    g = group(i)
    need(len(doc['arms'])==(0 if failed else 5),'incomplete record')
    scores = [recount_arm(r,g['keys'][j],doc['screens'][0]['start'],ARMS[j]) for j,r in enumerate(doc['arms'])]
    own = [row[k] for k,row in enumerate(scores[:4])]
    matrix = [[a['strict'] for a in row] for row in scores]
    if scores:
        need(not any(matrix[-1]),'idle falsely accepted')
    ok = matrix==[[u==v for v in range(4)] for u in range(5)]
    return dict(index=i,status='eligible' if ok else ('screen' if failed else 'motion'),
                excluded=failed,own=own,matrix=matrix,nominal=[row[0]['nominal20'] for row in scores])


def summary(records,ids,seal):
    rows = [assess(r,i,seal) for r,i in zip(records,ids,strict=True)]
    passed = [r['index'] for r in rows if r['status']=='eligible']
    runs = [r for r in rows if r['matrix']]
    return dict(status='closed',indices=list(ids),eligible=passed,screened=len(runs),replays=5*len(runs),
                own=sum(x['strict'] for r in runs for x in r['own']),diagonal=4*len(runs),
                swapped=sum(v for r in runs for j,row in enumerate(r['matrix'][:4]) for k,v in enumerate(row) if j!=k),
                idle_nominal=sum(r['nominal'][4] for r in runs),active_nominal=sum(sum(r['nominal'][:4]) for r in runs),
                meanings=len({tuple(task.generate(i,j)[0]['semantic']) for i in passed for j in range(4)}),
                graphs=len({tuple(group(i)['graph']) for i in passed}),sources=pin(records),rows=rows)


def permit(phase):
    previous = None
    if phase=='tail':
        doc = verify('pilot')
        passed = doc['summary']['eligible']
        need(len(passed)>=3 and len({task.STARTS[i][1] for i in passed})==2,'pilot gate')
        previous = pin(doc)
    return dict(plan=lock(),phase=phase,pilot=previous,groups=[group(i) for i in PHASES[phase]])


def verify(phase):
    order = permit(phase)
    need(read(HERE/(phase+'.release.json'))==order,'wrong release')
    doc = read(HERE/(phase+'.json.gz'))
    need(encode(summary(doc['records'],PHASES[phase],order['plan']))==encode(doc['summary']),'bad summary')
    return doc


def report(s):
    print(pin(s),{k:v for k,v in s.items() if k!='rows'})


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    for flag in ('syntax','freeze','collect'):
        mode.add_argument('--'+flag,action='store_true')
    for flag in ('release','verify'):
        mode.add_argument('--'+flag,choices=PHASES)
    a = cli.parse_args()
    if a.syntax:
        syntax()
    elif a.release:
        need(not (HERE/(a.release+'.json.gz')).exists(),'already closed')
        order = permit(a.release)
        save(HERE/(a.release+'.release.json'),order)
        print(pin(order))
    elif a.verify:
        report(verify(a.verify)['summary'])
    elif a.collect:
        rows = sorted([r for p in PHASES for r in verify(p)['records']],key=lambda r:r['index'])
        report(summary(rows,range(16),lock()))
    else:
        if a.freeze:
            save(HERE/'plan.json',plan())
        print(lock())
