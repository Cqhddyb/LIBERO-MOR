"""AT02b: census of the 880 reset pairs not run in AT02a. No policy or rendering."""
from __future__ import annotations

import argparse
import concurrent.futures as cf
from collections import Counter
import json
import os
from pathlib import Path
import traceback

from bank_audit import HERE, bank, encode, need, sha
from native_reset import BRANCHES, ROOT, configure, engine, native_check, observe, save, verdict
from verify_reset import check_fields, verify

PROTOCOL = 'AT02b-paired-handover-census-v1'
PRIOR = '6d9d6b51264002b179254cc3bde173d09d5efa55fca2300091295a59f56917ce'
BANK = 'e2c3d04e29535422dc631e8c48255d54ddda679d232d6393ccd81932dc4239b8'


def prior():
    for path,pin in [(HERE/'native_reset.py','b99f06573536f2fd06f6a9a578ec099f8887267120d8087e53b42cddc544ff7f'),
                     (ROOT/'scripts/vla_diag_atlas.py','2e8c2b139aa96ad9f24cb3a6f7fc383ec3323f896dea16c4e3daae72246c1715'),
                     (HERE/'reset.json',PRIOR)]:
        need(sha(path.read_bytes().replace(b'\r\n',b'\n'))==pin,'source changed: '+path.name)
    doc=json.loads((HERE/'reset.json').read_bytes())
    need(verify(doc)['accepted']==20 and doc['bank_sha256']==BANK==bank.manifest_digest(),'AT02a prerequisite')
    return doc


def schedule(previous):
    excluded={row['start_id'] for row in previous['rows']}
    jobs=[]
    for scene in bank.SCENES.values():
        for i in range(5):
            if scene.start(i)['start_id'] not in excluded:
                jobs.append((scene.id,i))
    need(len(excluded)==20 and len(jobs)==len(set(jobs))==880,'bad exclusion or overlap')
    return jobs


def key(scene,i):
    return dict(start_id=scene.start(i)['start_id'],
                pair_sha256=sha(encode([scene.compile(i,g)[0] for g in BRANCHES])))


def run_pair(payload):
    from libero.libero.envs.bddl_utils import robosuite_parse_problem
    slot,scene_id,i,root=payload
    scene=bank.SCENES[scene_id]
    folder=root/f'{slot:03d}'
    folder.mkdir(exist_ok=False)
    path=folder/'generated.bddl'
    out=[]
    for g in BRANCHES:
        m,text=scene.compile(i,g)
        native_check(m,text,path,robosuite_parse_problem)
        env=None
        try:
            env=engine(path,m['seed'])
            b=observe(env,scene,m['seed'])
        except Exception as exc:
            (folder/(g+'.error')).write_text(traceback.format_exc(),encoding='utf8')
            b=dict(exception=type(exc).__name__)
        finally:
            if env is not None:
                env.close()
        out.append(b)
    row=dict(**key(scene,i),branches=out)
    save(folder/'pair.json',row)
    return slot


def summary(previous, fresh):
    jobs=schedule(previous)
    need(len(fresh)==len(jobs),'incomplete census')
    rows={r['start_id']:r for r in previous['rows']}
    for (scene_id,i),row in zip(jobs,fresh,strict=True):
        need(set(row)=={'start_id','pair_sha256','branches'} and
             dict(start_id=row['start_id'],pair_sha256=row['pair_sha256'])==key(bank.SCENES[scene_id],i),
             'missing, reordered, duplicate or wrong input')
        simple={'start_id':row['start_id'],'branches':row['branches']}
        check_fields([simple])
        need(row['start_id'] not in rows,'duplicate prior')
        rows[row['start_id']]=simple
    need(len(rows)==900,'incomplete roster')
    counts=Counter()
    by_scene={}
    failures={}
    for scene in bank.SCENES.values():
        good=[]
        for i in range(5):
            sid=scene.start(i)['start_id']
            branches=rows[sid]['branches']
            v=verdict(branches)
            counts.update(v)
            if v['accepted']:
                good.append(i)
            else:
                reasons=set()
                for b in branches:
                    if 'exception' in b:
                        reasons.add('exception')
                    else:
                        reasons.update(k for k in ('moving','off_surface','contact','true_predicates') if b[k])
                if not v['equal_handover']:
                    reasons.add('unmatched_or_missing_handover')
                failures[sid]=sorted(reasons)
        by_scene[scene.id]=good
    return dict(groups=900,reused=20,new_groups=880,new_environments=1760,total_branches=1800,
                scenes_all_five=sum(len(g)==5 for g in by_scene.values()),**counts,
                eligible_reset_indices=by_scene,failures=failures,policy_runs=0)


def report(previous,records):
    return dict(protocol=PROTOCOL,bank_sha256=BANK,prior_sha256=PRIOR,branch_order=list(BRANCHES),
                stack=previous['stack'],summary=summary(previous,records),new_pairs=records)


def compact(doc):
    return {k:v for k,v in doc['summary'].items() if type(v) is int}


def run(work,workers,previous):
    jobs=schedule(previous)
    work.mkdir(parents=True,exist_ok=False)
    os.environ.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
    need(configure(work)==previous['stack'],'host dependency change')
    save(work/'schedule.json',dict(protocol=PROTOCOL,workers=workers,jobs=jobs))
    print('START',PROTOCOL,len(jobs),workers,flush=True)
    with cf.ProcessPoolExecutor(max_workers=workers) as pool:
        tasks=[(n,scene,i,work) for n,(scene,i) in enumerate(jobs)]
        for idx,slot in enumerate(pool.map(run_pair,tasks,chunksize=1)):
            need(idx==slot,'invalid worker index')
            if (idx+1)%20==0:
                print('RECORDED',idx+1,'of',len(jobs),flush=True)
    receipts=[json.loads((work/f'{i:03d}'/'pair.json').read_bytes()) for i in range(len(jobs))]
    doc=report(previous,receipts)
    save(work/'census.json',doc)
    print(compact(doc),flush=True)
    return 0 if doc['summary']['accepted']==900 else 2


def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run',type=Path,metavar='NEW_PRIVATE_DIRECTORY')
    mode.add_argument('--verify',type=Path,metavar='RECEIPT')
    mode.add_argument('--plan',action='store_true')
    p.add_argument('--workers',type=int,choices=range(1,5),default=3)
    args=p.parse_args()
    base=prior()
    if args.run is not None:
        return run(args.run.resolve(),args.workers,base)
    if args.verify is not None:
        raw=args.verify.read_bytes().replace(b'\r\n',b'\n')
        need(sha(raw)=='1d4af58a4fcbd39fd8b0ccdbea632b5d31a65231259dd887b62312a55523042b',
             'not the published AT02b result')
        doc=json.loads(raw)
        need(encode(report(base,doc['new_pairs']))+b'\n'==raw,'census or summary drift')
        print('Receipt verified (not an assertion of feasibility):',sha(raw),compact(doc))
    else:
        print('Frozen roster:',len(schedule(base)),'new,',len(base['rows']),'reused; no simulations')
    return 0


if __name__=='__main__':
    raise SystemExit(main())
