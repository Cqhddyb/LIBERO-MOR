"""Offline registration, eligibility, raw signal recount and closed-phase inventory."""
import argparse
from collections import Counter
from functools import lru_cache
from importlib.metadata import version
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PREV = HERE.parent/'codex-367-atlas-depth-alignment'
sys.path[:0] = [str(ROOT/'scripts'),str(PREV)]
import vla_diag_atlas_distractor_alignment as task
import tail367 as old
import plan367 as parent
from plan367 import ARMS, STACK, VIEWS, check_spec, encode, need, pin, read, save, sha256

PILOT = (0,12)
PHASES = dict(pilot=PILOT,tail=tuple(i for i in range(16) if i not in PILOT))


def sha(b):
    return sha256(b).hexdigest()


def group(i):
    jobs = [task.generate(i,j)[0] for j in (0,1)]
    left,right = jobs
    need(all(left[k]==right[k] for k in ('index','seed','graph','items','zones_mm','atoms')) and
         left['semantic']==right['semantic'][::-1] and len(set(left['items']))==3,'changed pair')
    requests = [job['request'] for job in jobs]
    return dict(index=i,seed=left['seed'],graph=left['graph'],requests=requests,
                keys=[pin([task.VERSION,parent.RULE,requests,arm]) for arm in ARMS])


def plan():
    need(parent.locked()==old.PLAN,'old controller or judge drift')
    groups = [group(i) for i in range(16)]
    prev = read(PREV/'plan.json')['groups']
    for k in ('keys','requests','seed','graph'):
        def all_of(rows):
            return {v for row in rows for v in (row[k] if k in ('keys','requests') else [row[k]])}
        need(len(all_of(groups))==dict(keys=48,requests=32,seed=16,graph=4)[k] and
             not all_of(groups)&all_of(prev),'duplicate '+k)
    paths = [Path(__file__),HERE/'run373.py',PREV/'tail367.py',Path(task.__file__)]
    return dict(version=task.VERSION,parent=old.PLAN,groups=groups,phases={k:list(v) for k,v in PHASES.items()},
                horizon=task.TICKS,wall_ns=task.WALL_NS,hz=20,pixels=12,arms=list(ARMS),
                sources={p.relative_to(ROOT).as_posix():sha(p.read_bytes().replace(b'\r\n',b'\n')) for p in paths})


def lock():
    p = plan()
    need(encode(p)==encode(read(HERE/'plan.json')),'manifest or source drift')
    return pin(p)


def screen(pair):
    try:
        excluded = old.audit.screen(pair)
    except ValueError as exc:
        if str(exc)!=old.MISMATCH:
            raise
        return old.rejected(pair)
    if pair[0]['pixels'][2]<12:
        excluded.append('distractor_visibility')
    return excluded


def assess(d,i,seal):
    g = group(i)
    need(set(d)=={'plan','index','screens','arms'} and d['plan']==seal and type(d['index']) is int
         and d['index']==i,'wrong reset')
    excluded = screen(d['screens'])
    need(type(d['arms']) is list and len(d['arms'])==(0 if excluded else 3),'partial or forbidden attempts')
    scores = [old.audit.recount_arm(row,g['keys'][j],d['screens'][0]['start'],ARMS[j])
              for j,row in enumerate(d['arms'])]
    own = [scores[j][j]['strict'] for j in (0,1)] if scores else []
    crossed = [scores[j][1-j]['strict'] for j in (0,1)] if scores else []
    status = ('excluded' if excluded else 'ambiguous' if any(crossed) else 'eligible' if all(own) else
              'one-sided' if any(own) else 'neither')
    return dict(index=i,graph=g['graph'],status=status,excluded=excluded,own=own,swapped=crossed,
                arm_scores=pin(scores),pixels=d['screens'][0]['pixels'])


def summary(docs,ids,seal):
    need(len(docs)==len(ids) and len(set(ids))==len(ids),'partial roster')
    rows = [assess(d,i,seal) for d,i in zip(docs,ids,strict=True)]
    eligible = [r['index'] for r in rows if r['status']=='eligible']
    need(len({d['screens'][0]['start']['reset'] for d in docs})==len(ids),'repeated state history')
    return dict(plan=seal,records=pin(docs),rows=rows,eligible=eligible,status=dict(Counter(r['status'] for r in rows)),
                controls=sum(len(d['arms']) for d in docs),intended=sum(sum(r['own']) for r in rows),
                crossed=sum(sum(r['swapped']) for r in rows),requests=2*len(eligible))


def verify(phase):
    doc = read(HERE/(phase+'.json.gz'))
    need(set(doc)=={'records','summary'} and encode(doc['summary'])==
         encode(summary(doc['records'],PHASES[phase],lock())),'changed evidence')
    return doc


def permit(phase):
    need(phase in PHASES,'wrong phase')
    parent_pin = None
    if phase=='tail':
        pilot = verify('pilot')
        need(pilot['summary']['eligible'] and not pilot['summary']['crossed'],'ineligible pilot')
        parent_pin = pin(pilot)
    return dict(plan=lock(),phase=phase,pilot=parent_pin,groups=[group(i) for i in PHASES[phase]])


@lru_cache(None)
def all_docs():
    records = [r for phase in PHASES for r in verify(phase)['records']]
    rows = sorted(records,key=lambda r:r['index'])
    stats = summary(rows,list(range(16)),lock())
    return rows,stats


def syntax():
    from runpy import run_path
    from tempfile import TemporaryDirectory
    need(all(version(k)==v for k,v in STACK.items()),'parser stack drift')
    parse = run_path(str(parent.PARSER))['robosuite_parse_problem']
    bddl,meanings = set(),set()
    with TemporaryDirectory() as folder:
        for i in range(16):
            for j in (0,1):
                job,text = task.generate(i,j)
                path = Path(folder)/(job['bddl']+'.bddl')
                path.write_bytes(text.encode())
                check_spec(job,parse(str(path)))
                bddl.add(job['bddl'])
                meanings.add(tuple(job['semantic']))
    need(len(bddl)==32 and len(meanings)==4 and not {'mujoco','robosuite','torch'}&set(sys.modules),'bad compiler')
    print('syntax',len(bddl),len(meanings),pin(sorted(bddl)))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--syntax',action='store_true')
    mode.add_argument('--freeze',action='store_true')
    mode.add_argument('--release',choices=PHASES)
    mode.add_argument('--verify',choices=PHASES)
    mode.add_argument('--collect',action='store_true')
    opt = cli.parse_args()
    if opt.syntax:
        syntax()
    elif opt.release:
        need(not (HERE/(opt.release+'.json.gz')).exists() and not (HERE/'tail.json.gz').exists(),'closed')
        order = permit(opt.release)
        save(HERE/'release.json',order)
        print('release',pin(order))
    elif opt.verify:
        d = verify(opt.verify)
        print(pin(d),{k:v for k,v in d['summary'].items() if k!='rows'})
    elif opt.collect:
        _,stats = all_docs()
        print(pin(stats),{k:v for k,v in stats.items() if k!='rows'})
    else:
        if opt.freeze:
            save(HERE/'plan.json',plan())
        print('plan',lock())
