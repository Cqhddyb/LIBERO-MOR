"""A complete panel is required. Disjoint interventions share the original control arm."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit268 as audit
from audit268 import HERE,OLD,PLAN,old,read,digest,need,quality
import vla_diag_rua_motion_factorial as factorial


def panel(groups):
    need(len(groups)==63,'one source and one scale, all 63 common starts required')
    conditions = {}
    for k in factorial.ARMS:
        visits = [group[k] for group in groups.values()]
        flags,holds = zip(*(quality.events(x['physical']['process']) for x in visits),strict=True)
        outcomes = Counter(quality.follow.classify(v,280) for v in holds)
        process = dict(ever_strict=sum(v['ever_strict'] for v in flags),
                       lost=sum(t['endpoint_strict_loss'] is True for t in holds),
                       lost_after_hold=sum(t['endpoint_strict_loss'] is True and t['strict20'] is True for t in holds),
                       strict20={s:outcomes[s] for s in quality.follow.CATEGORIES})
        if k in ('xyz','rot'):
            process.update(first_numeric=dict(Counter(str(x['wire']['first']) for x in visits)),
                           first_wire=dict(Counter(str(x['wire']['first_wire']) for x in visits)),
                           first_state=dict(Counter(str(x['change']['first_state']) for x in visits)),
                           different_end=sum(x['change']['different_end'] for x in visits))
        conditions[k] = process
    events = {i:{k:quality.events(v['physical']['process']) for k,v in group.items()} for i,group in groups.items()}
    measures = {field:factorial.panel({i:{k:f[field] for k,(f,_) in row.items()} for i,row in events.items()})
                for field in ('strict','tolerant','ever_strict','other_run3')}
    common = {i:{k:t['strict20'] for k,(_,t) in row.items()} for i,row in events.items()
              if all(t['followed'] for _,t in row.values())}
    return dict(conditions=conditions,metrics=measures,common_holds=factorial.panel(common) if common else None)


def calculate():
    rows = audit.receipts()
    need(len(rows)==504,'no score for unfinished arms')
    entries,reference,verified = audit.checked(rows)
    prior = read(OLD/'card.json')
    need(digest(prior)==audit.load('plan.json.gz',PLAN)['control_card']==digest(audit.card.verified()),'history changed')
    results = {}
    for source in old.SOURCES:
        results[source] = {}
        for mode in old.MODES[1:]:
            groups = {}
            for i,(_,r,_) in enumerate(entries):
                if r['source']!=source:
                    continue
                groups[str(r['slot'])] = dict(original=reference[i]['f32'],xyz=verified[i]['xyz',mode],
                                             rot=verified[i]['rot',mode],both=reference[i][mode])
            results[source][mode] = panel(groups)
    return dict(schema='rua-motion-groups-v1',arms=list(factorial.ARMS),plan=PLAN,receipts=digest(rows),
                parent=digest(prior),paired_starts=63,original_starts=68,excluded_pairs=5,original_score=None,
                reused=378,new_controls=len(rows),new_policy_trials=0,per_source=results)


def verify(write=False):
    result = calculate()
    independent = subprocess.check_output([sys.executable,'-B','-I','-S',str(HERE/'independent268.py'),'--json'])
    need(digest(result)==digest(json.loads(independent)),'independent report mismatch')
    path = HERE/'card.json'
    if write:
        with path.open('xb') as f:
            f.write(json.dumps(result,sort_keys=True,separators=(',',':'),allow_nan=False).encode()+b'\n')
    need(digest(result)==digest(read(path)),'report drift')
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true')
    card = verify(parser.parse_args().write)
    print(digest(card))
    for source,scales in card['per_source'].items():
        for m,summary in scales.items():
            strict = summary['metrics']['strict']
            print(source,m,strict['ones'],strict['patterns'],strict['interaction_sum'])
