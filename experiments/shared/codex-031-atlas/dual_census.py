"""AT02f. Extend the locked two-transfer control by set difference, not a new pilot."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path

from bank_audit import HERE, bank, encode, need, sha
import robot_witness as w

PROTOCOL = 'AT02f-dual-witness-census-v1'
PREVIOUS = 'd1eb80a8f2fd325cf76ae2c641c745aca5034d9ba7d5c31a8417309a47b1fa40'
LOCK = {'robot_witness.py':'c0ff2d168454f0e9e1241cffbee4641324f667acaa9518a4a7c1b01caa15c72c',
        'witness_geometry.py':'bae5f49dcb3243f5e66b7991320fb2f819f71c4bb63468204491dc45e1bb3d2c',
        'pose_controls.py':'258424813a5837f58fd79d5604371330c92fe7e486b2fe69cee2488ef9ca76bc'}


def schedule():
    for name,pin in LOCK.items():
        need(sha((HERE/name).read_bytes().replace(b'\r\n',b'\n'))==pin, 'controller code drift')
    blob = (HERE/'witnesses.json').read_bytes().replace(b'\r\n',b'\n')
    need(sha(blob)==PREVIOUS, 'prior receipt drift')
    stack,jobs = w.geo.roster()
    all_cases = [(j,g) for j in jobs for g in w.BRANCHES]
    pilot = [p for p in all_cases if w.geo.pilot(p[0])]
    old = w.report(json.loads(blob)['rows'],pilot)
    need(encode(old)+b'\n'==blob,'prior count mismatch')
    used = {r['key'] for r in old['rows']}
    fresh = [p for p in all_cases if w.identity(*p) not in used]
    ids = {w.identity(*p) for p in fresh}
    need(len(used)==40 and not ids & used and len(fresh)==len(ids)==320 and
         all(not w.geo.pilot(j) for j,g in fresh),'missing, repeated or overlapping requests')
    return stack,old,fresh,all_cases


def failures(rows, planned):
    phases = Counter()
    for r,(_,goal) in zip(rows,planned,strict=True):
        counts = w.score(goal,r['physical'])
        phase = next((k for k in ('both_gripped','both_lifted','both_carried','both_supported','strict','witnessed')
                      if not counts[k]), 'complete')
        phases[phase] += 1
    return phases


def report(rows, plan):
    stack,old,fresh,all_cases = plan
    new = w.report(rows,fresh,PROTOCOL)['summary']
    by_key = {r['key']:r for r in old['rows']+rows}
    need(len(by_key)==360,'incomplete merge')
    merged = [by_key[w.identity(*p)] for p in all_cases]
    summary = w.report(merged,all_cases,PROTOCOL)['summary']
    summary['first_missing_check'] = failures(merged,all_cases)
    n = len({bank.SCENES[j['scene']].detail(g)['semantic_id'] for j,g in all_cases})
    need(n==180 and summary['total']['n']==360, 'coverage')
    summary['semantic_denominator'] = n
    return dict(protocol=PROTOCOL,stack=stack,source=PREVIOUS,privileged=True,policy_calls=0,
                reused=old['summary']['total'],new=new['total'],rows=rows,summary=summary)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run',type=Path)
    mode.add_argument('--verify',type=Path)
    parser.add_argument('--workers',type=int,choices=range(1,5),default=4)
    args = parser.parse_args()
    plan = schedule()
    if args.run:
        root = args.run.resolve()
        os.environ.update(CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
        w.run(root,args.workers,plan[0],plan[2],PROTOCOL)
        raw = (root/'witnesses.json').read_bytes()
        rows = json.loads(raw)['rows']
        need(encode(w.report(rows,plan[2],PROTOCOL))+b'\n'==raw, 'execution drift')
        path = root/'dual_census.json'
        w.save(path, report(rows,plan))
    else:
        path = args.verify
    raw = path.read_bytes().replace(b'\r\n',b'\n')
    doc = report(json.loads(raw)['rows'],plan)
    need(encode(doc)+b'\n'==raw,'modified census')
    print(sha(raw),doc['summary']['total'],doc['summary']['first_missing_check'])
