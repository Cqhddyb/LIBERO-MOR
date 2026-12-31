"""Reconstruct every blinded input commitment and audit both arms without a simulator."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
REF = HERE.parent/'codex-379-rua-midreach-visual-tools'
DEV = HERE.parent/'codex-381-rua-visual-exposure'
sys.path[:0] = [str(ROOT/'scripts'),str(REF),str(DEV)]
import vla_diag_rua_same_view as task
import read379 as old
import distances381 as d
from read379 import enc, sha, need, pin, read, save, wire

VERSION = 'rua-same-view-intent-v1'
SCHEDULE = '6b05253963499befd4b40877ff744d0e9dbaa42a9f63d3f01a6b0689a7d161ee'
DISTANCES = 'c5c6fb9c65cda501d8310c19e7ab061b5f5321e276510827d334d53dc82538d9'
INDICES = old.task.INDICES
PHASES = old.ref.PHASES


def cue(q):
    access,i,_,event,intent = q
    job = old.task.generate(i,intent)[0]
    message = None
    if access=='sensor':
        if event=='sham':
            message = 'No object moved.'
        else:
            obj = job['items'][task.EVENTS.index(event)-1]
            message = 'The '+old.task.scene.atlas.label(obj)+' moved sideways.'
    return task.prompt(job['instruction'],bool(INDICES.index(i)%2),message)


def ticket(x,access,role):
    q = (access,x['index'],x['role'],x['event'],role)
    text = cue(q)
    header = sha(wire.header(text,x['images']))
    return dict(case=list(q),header=header,key=pin([VERSION,header]),source=x['key'],images=x['images'])


def check(items,ids):
    need(len(items)==len({x['header'] for x in items})==len({x['key'] for x in items})==24*len(ids),
         'duplicate or missing prompt')
    images,body,first = {},{},{}
    for row in items:
        q = tuple(row['case'])
        access,i,arm,e,r = q
        frames = row['images']
        need(i in ids and access in task.ACCESS and e in task.EVENTS and arm in (0,1) and r in (0,1) and
             len(frames)==2 and all(old.valid(h) for h in frames) and
             images.setdefault((i,arm,e),frames)==frames and first.setdefault((i,arm),frames[0])==frames[0],
             'incomplete or unmatched frames')
        text = cue(q)
        # Swapping the instruction must not change the rest of the message, even in the sensor arm.
        rest = text.split('\n',1)[1]
        k = access,i,e if access=='sensor' else None
        need(body.setdefault(k,rest)==rest and row['header']==sha(wire.header(text,frames)) and
             row['key']==pin([VERSION,row['header']]),'side channel or header drift')
    need(len(set(map(tuple,images.values())))==len(ids)*6 and len(set(first.values()))==len(ids)*2,
         'picture aliasing')


def plan():
    p = d.locked()
    need(pin(p)==SCHEDULE and task.TOOLS==wire.TOOLS and task.EVENTS==old.task.EVENTS,'changed panel')
    items = sorted([ticket(x,a,r) for x in p['test'] for a in task.ACCESS for r in (0,1)],key=lambda x:x['header'])
    check(items,INDICES)
    legacy = {h for g in read(REF/'plan.json')['phases'].values() for x in g for h in [x['key'],*x['calls']]}
    need(not legacy.intersection(x['key'] for x in items) and not any(
        cue(x['case'])==old.cue(tuple(x['case'][1:4])) for x in items),'overlap with online trials')
    sources = (Path(task.__file__),Path(__file__))
    return dict(version=VERSION,source=SCHEDULE,items=items,
                code={x.relative_to(ROOT).as_posix():sha(x.read_bytes().replace(b'\r\n',b'\n')) for x in sources})


def locked():
    p = plan()
    need(enc(p)==enc(read(HERE/'plan.json')),'panel drift')
    return p


def controls():
    roster = locked()['items']
    p,doc = d.verify()
    need(pin(doc)==DISTANCES and pin(p)==SCHEDULE,'changed prior selector')
    by = {x['key']:x['votes'] for x in doc['choices']}
    out = {}
    for name in ('A','B','always_keep','tracker_match'):
        answers = {}
        for x in roster:
            q = tuple(x['case'])
            a,i,_,e,r = q
            if name in ('A','B'):
                v, = [v for v in by[x['source']] if v['bank']=='AB'.index(name) and v['view']=='current']
                act = v['redirect']
            elif name=='always_keep':
                act = False
            else:
                # Text interpreter explicitly restricted to the privileged message.
                if a=='visual':
                    answers[q] = None
                    continue
                text = cue(q)
                obj = text.split('slide only the ',1)[1].split(' without lifting',1)[0]
                act = f'Independent object tracker: The {obj} moved sideways.\n' in text
            answers[q] = 'redirect' if act else 'keep'
        stats = task.score(INDICES,answers)
        out[name] = stats['sensor' if name=='tracker_match' else 'visual']
    return dict(plan=pin(locked()),source=DISTANCES,reference=out)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--freeze',action='store_true')
    mode.add_argument('--controls',action='store_true')
    mode.add_argument('--publish-controls',action='store_true')
    args = cli.parse_args()
    if args.controls or args.publish_controls:
        doc = controls()
        if args.publish_controls:
            save(HERE/'controls.json',doc)
        need(enc(doc)==enc(read(HERE/'controls.json')),'controls drift')
        print(pin(doc),doc['reference'])
    else:
        if args.freeze:
            save(HERE/'plan.json',plan())
        print(pin(locked()))
