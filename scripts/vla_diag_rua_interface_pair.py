"""Paired online RUA interface check for two complete, independently sealed ledgers.

A different second action can be a response to a different observation. Never
count that as a disagreement on a shared input if the first actions diverged.
"""
import argparse
import json
from pathlib import Path
from random import Random
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import vla_diag_rua_fresh as host
from vla_diag_rua_named_skills import handbacks
from vla_diag_rua_fresh import need, pin
import audit300

OUTCOMES = ('strict','witnessed','low_impact')
METRICS = ('retry','second_ok',*OUTCOMES)
SPLITS = ('invalid','different_first','different_second_only','same')
GOALS = host.h.base.GOALS


def readout(row):
    reg,doc = row['registration'],row['receipt']
    ds = doc['decisions']
    values = tuple(d['value'] for d in ds)
    valid = len(values)==2 and values[-1] in host.api.VALUES
    y = doc['outcome']
    need((y is not None)==valid and (not valid or all(type(y[k]) is bool for k in OUTCOMES)),
         'outcomes must be measured or explicitly censored')
    second = valid and (values[1]=='true')==(reg['goal'][-1]=='r')
    return values,dict(retry=values[0]=='true',second_ok=second,**{k:valid and y[k] for k in OUTCOMES})


def match(q,a,b):
    """Join previously verified records. Session and grant identifiers are participant-specific."""
    left,right = a['receipt'],b['receipt']
    for r in (a,b):
        reg,doc = r['registration'],r['receipt']
        need(q['index']==r['index'] and all(reg[k]==q[k] for k in ('goal','initial','objects')) and
             doc['returns'][0]['end']['state']==q['handback'] and doc['decisions'][0]['tick']==280 and
             doc['decisions'][0]['rgb']==q['rgb'],'unmatched first request, physical hand-back or views')
    need(a['registration']['state']==b['registration']['state'],'different initial state')
    x,u = readout(a)
    y,v = readout(b)
    shared = x[0]==y[0] and x[0]!='INVALID'
    if shared:
        need(left['returns'][1]['end']['state']==right['returns'][1]['end']['state'] and
             left['decisions'][1]['tick']==right['decisions'][1]['tick']==560 and
             left['decisions'][1]['rgb']==right['decisions'][1]['rgb'],'different second input on same actions')
    if x==y:
        need(a['physical']==b['physical'] and pin(left['outcome'])==pin(right['outcome']),
             'same commands changed the path or outcome')
    invalid = 'INVALID' in x+y
    split = ('invalid' if invalid else 'different_first' if x[0]!=y[0] else
             'different_second_only' if x[1]!=y[1] else 'same')
    return dict(slot=q['slot'],goal=q['goal'],initial=q['initial'],split=split,left=u,right=v,
                first=pin([q['reset'],q['prefix'],q['handback'],q['rgb']]),
                second_shared=shared,second_asked_both=len(x)==len(y)==2,
                second_reply_diff=len(x)==len(y)==2 and x[1]!=y[1])


def counts(pairs):
    cells = dict(both=0,left_only=0,right_only=0,neither=0)
    for u,v in pairs:
        need(type(u) is type(v) is bool,'nonbinary observation')
        cell = ('both' if v else 'left_only') if u else ('right_only' if v else 'neither')
        cells[cell] += 1
    return dict(cells,n=sum(cells.values()),delta=cells['right_only']-cells['left_only'])


def intervals(groups):
    """Paired percentile intervals. Each resampling unit contributes all four cells."""
    n = len(groups)
    need(n>0 and all(len(g)==4 for g in groups),'incomplete cluster')
    rng = Random(311)
    diffs = [[sum(r['right'][k]-r['left'][k] for r in group) for group in groups] for k in METRICS]
    draws = [[] for _ in METRICS]
    for _ in range(10000):
        ids = [rng.randrange(n) for _ in range(n)]
        for arr,delta in zip(draws,diffs,strict=True):
            arr.append(sum(delta[j] for j in ids))
    out = {}
    for k,arr,delta in zip(METRICS,draws,diffs,strict=True):
        arr.sort()
        out[k] = dict(delta_pp=round(25*sum(delta)/n,4),
                      percentile95_pp=[round(25*arr[j]/n,4) for j in (249,9749)])
    return dict(seed=311,draws=10000,clusters=n,unit='whole_reset',method='nearest-rank',metrics=out)


def summarize(panel):
    cells = {}
    for r in panel:
        key = r['slot'],r['initial'],r['goal']
        need(key not in cells and r['split'] in SPLITS,'duplicate or unclassified cell')
        cells[key] = r
    ids = sorted({s for s,_,_ in cells})
    need(ids and set(cells)=={(s,b,g) for s in ids for b in GOALS for g in GOALS},'incomplete reset')
    by_goal = [[cells[s,b,g] for b in GOALS] for s in ids for g in GOALS]
    by_dispatch = [[cells[s,b,g] for g in GOALS] for s in ids for b in GOALS]
    groups = [[cells[s,b,g] for b in GOALS for g in GOALS] for s in ids]
    need(all(a['first']==b['first'] for a,b in by_dispatch) and
         all(a['first']!=b['first'] for a,b in by_goal),'wrong initial assignment or views')
    def paired(parts,fields):
        return {k:counts((all(r['left'][k] for r in part),all(r['right'][k] for r in part))
                         for part in parts) for k in fields}
    def table(items):
        return {k:counts((r['left'][k],r['right'][k]) for r in items) for k in METRICS}
    total = table(panel)
    strata = {k:table([r for r in panel if r['split']==k]) for k in SPLITS}
    need(all(sum(t[k][cell] for t in strata.values())==v
             for k,d in total.items() for cell,v in d.items()),'gain and loss counts do not close')
    need(all(strata['same'][k]['left_only']==strata['same'][k]['right_only']==0 for k in METRICS),
         'outcome changed on an identical path')
    def second(shared):
        rows = [r for r in panel if r['second_asked_both'] and r['second_shared'] is shared]
        return dict(n=len(rows),different_replies=sum(r['second_reply_diff'] for r in rows))
    return dict(positions=len(panel),resets=len(ids),matched_prefixes=len(by_dispatch),
                shared_second=second(True),post_divergence_second=second(False),
                second_missing=sum(not r['second_asked_both'] for r in panel),
                total=total,by_decision=strata,by_instruction=paired(by_goal,OUTCOMES),
                by_dispatch=paired(by_dispatch,OUTCOMES),all_four=paired(groups,OUTCOMES),
                paired_uncertainty=intervals(groups),join=pin(panel))


def compare_verified(panel,left,right):
    """After host, worker and ledger checks. Rebind every measured path, including partial ones."""
    need(panel in ('dev','transfer'),'do not score synthetic or partial panels')
    ids = host.v1.PANELS[panel]
    roster,bank = host.v1.p.public(),audit300.reference()
    need(pin(roster)==host.v1.ROSTER and len(left)==len(right)==len(ids),'missing trial or different roster')
    controls = dict(left=handbacks(left),right=handbacks(right))
    joined = []
    for i,a,b in zip(ids,left,right,strict=True):
        q = roster[i]
        start = 4*(i//2)
        options = bank[start:start+4]
        need(all(r['physical']['commands'][0]==q['prefix'] and r['physical']['ends'][0]==q['handback']
                 for r in options),'changed command prefix')
        for r in (a,b):
            need(host.api.verify(r['registration'],r['receipt']) and r['replay']['physical']==r['physical'] and
                 r['replay']['images']==[d['packet'] for d in r['receipt']['decisions']], 'unverified hand-back')
            host.control(q,r,options)
        joined.append(match(q,a,b))
    return dict(schema='rua-live-interface-pair-v1',panel=panel,rows=dict(left=pin(left),right=pin(right)),
                controls=controls,**summarize(joined))


def external(path,lock):
    data = host.v1.read(path)
    plan = data['plan']
    need(plan['panel'] in ('dev','transfer'),'not a complete test panel')
    reader = host if plan['schema']==host.PROFILE else host.v1
    reader.score(data,lock)
    return plan['panel'],data['records']


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ('left','right'):
        cli.add_argument('--'+name,type=Path,required=True,help='complete canonical host ledger.json')
        cli.add_argument('--'+name+'-plan',required=True,help='independently trusted plan digest')
    args = cli.parse_args()
    panel,left = external(args.left,args.left_plan)
    other,right = external(args.right,args.right_plan)
    need(panel==other,'never pool development and transfer')
    print(json.dumps(compare_verified(panel,left,right),indent=2,sort_keys=True))
