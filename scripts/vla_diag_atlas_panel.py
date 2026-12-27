"""Join matched process events from a pre-registered roster; never infer missing scores.

The public verifier rechecks all source ledgers. `score` is for your own already
verified outcomes: it checks alignment and denominators, not the simulator.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

VERSION = 'atlas-matched-process-v1'
EVENTS = ('touch','grasp','ever_strict','strict','tolerant','first_pass','extra_close','regrasp',
          'with_light_contact','other_run3','strict20_if_followed','endpoint_loss_if_reached')
STATES = ('eligible','invalid','NC','not_run')


def require(ok,why):
    if not ok:
        raise ValueError(why)


def digest(obj):
    data = json.dumps(obj,sort_keys=True,allow_nan=False,separators=(',',':')).encode()
    return hashlib.sha256(data).hexdigest()


def rate(xs):
    values = [x for x in xs if x is not None]
    require(all(type(x) is bool for x in values),'event must be boolean or explicitly undefined')
    return dict(n=sum(values),d=len(values),rate=sum(values)/len(values) if values else None)


def events(row):
    require(set(row)==set(EVENTS),'incomplete process events')
    for name,value in row.items():
        require(type(value) is bool or (value is None and name in EVENTS[-2:]),'invalid event: '+name)
    reached = row['ever_strict']
    require(row['endpoint_loss_if_reached'] is (not row['strict'] if reached else None) and
            (reached or not row['strict'] and row['strict20_if_followed'] is None),'invalid follow-up')
    require(not row['first_pass'] or (row['strict'] and row['tolerant'] and not row['extra_close']
            and not row['regrasp'] and not row['with_light_contact']),'invalid first pass')
    require(not row['with_light_contact'] or row['tolerant'],'contact label without tolerant pass')
    return row


def index(plan,pin,rows):
    require(set(plan)=={'schema','identity','axes','starts'} and plan['schema']==VERSION and digest(plan)==pin,
            'roster is not the independently registered plan')
    require(isinstance(plan['identity'],(str,dict)) and plan['identity'],'missing model identity')
    axes = plan['axes']
    require(type(axes) is list and axes and 'clean' not in axes and len(set(axes))==len(axes)
            and all(type(a) is str and a for a in axes),'invalid axes')
    matrix, seen, jobs = {},set(),set()
    for item in plan['starts']:
        require(set(item)=={'task','start','keys'} and all(type(item[k]) is str and item[k] for k in ('start','task')),
                'missing start identity')
        slot = item['task'],item['start']
        keys = item['keys']
        require(slot not in seen and set(keys)==set(axes)|{'clean'} and
                all(type(v) is str and v for v in keys.values()) and len(set(keys.values()))==len(keys) and
                jobs.isdisjoint(keys.values()),'duplicate or missing condition')
        seen.add(slot)
        jobs.update(keys.values())
        matrix[keys['clean']] = dict(plan=item,values={})
    require(matrix,'empty panel')
    for r in rows:
        require(set(r)=={'key','reference','axis','status','events'} and r['reference'] in matrix,'bad reference')
        cell,axis = matrix[r['reference']],r['axis']
        require(cell['plan']['keys'].get(axis)==r['key'] and axis not in cell['values'] and r['key'] in jobs,
                'wrong or repeated binding')
        require(r['status'] in STATES,'unknown status')
        if r['status']=='eligible':
            events(r['events'])
        else:
            require(r['events'] is None,'unmeasured is not a zero')
        cell['values'][axis] = r
    require(len(rows)==len(jobs),'absent rows: explicitly mark not_run')
    return matrix


def paired(left,right,metric):
    states = Counter((a[metric],b[metric]) for a,b in zip(left,right,strict=True))
    return dict(both=states[True,True],lost=states[True,False],gained=states[False,True],neither=states[False,False])


def score(plan,pin,rows):
    matrix = index(plan,pin,rows)
    axes = ['clean']+plan['axes']
    result = {}
    for axis in axes:
        status = Counter()
        clean,actual,tasks = [],[],{}
        for cell in matrix.values():
            values = cell['values']
            now,old = values[axis],values['clean']
            status[now['status']] += 1
            if old['status']!='eligible' or now['status']!='eligible':
                continue
            clean.append(old['events'])
            actual.append(now['events'])
            tasks.setdefault(cell['plan']['task'],[]).append(now['events']['strict'])
        result[axis] = dict(status=dict(status),matched=len(actual),
            comparisons={k:paired(clean,actual,k) for k in ('strict','tolerant')},
            events={k:rate(v[k] for v in actual) for k in EVENTS},
            strict_by_task={k:rate(v) for k,v in tasks.items()},
            task_ever_strict=rate(any(v) for v in tasks.values()))
    complete = {key:cell for key,cell in matrix.items() if all(v['status']=='eligible' for v in cell['values'].values())}
    common = {}
    for metric in ('strict','tolerant'):
        starts = []
        for cell in complete.values():
            values = cell['values']
            base = values['clean']['events'][metric]
            changes = [a for a in axes[1:] if values[a]['events'][metric]!=base]
            starts.append(dict(task=cell['plan']['task'],start=cell['plan']['start'],clean=base,changed=changes))
        passes = [s for s in starts if s['clean']]
        common[metric] = dict(clean_pass=len(passes),retained_all_given_clean=rate(not s['changed'] for s in passes),
            retained_all=rate(s['clean'] and not s['changed'] for s in starts),
            loss_events=sum(len(s['changed']) for s in passes),
            distinct_losses=sum(bool(s['changed']) for s in passes),
            distinct_gains=sum(not s['clean'] and bool(s['changed']) for s in starts),cells=starts)
    return dict(schema=VERSION,plan=pin,expected_rows=len(rows),clean_starts=len(matrix),
                common_starts=len(complete),by_axis=result,intersection=common)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    subs = ap.add_subparsers(dest='action',required=True)
    subs.add_parser('verify',help='recount the public Atlas development panel')
    cmd = subs.add_parser('score',help='summarize your independently verified process rows')
    cmd.add_argument('--plan',required=True,type=Path)
    cmd.add_argument('--pin',required=True)
    cmd.add_argument('--rows',required=True,type=Path)
    args = ap.parse_args()
    if args.action=='verify':
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'experiments/shared/codex-109-atlas-matched-process-card'))
        import join109
        join109.display(join109.check())
    else:
        result = score(json.loads(args.plan.read_bytes()),args.pin,json.loads(args.rows.read_bytes()))
        print(json.dumps(result,allow_nan=False,indent=2,sort_keys=True))


if __name__=='__main__':
    main()
