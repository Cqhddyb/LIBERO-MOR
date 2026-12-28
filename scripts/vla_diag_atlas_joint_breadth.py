"""Cross-workspace coverage of the same physical subgoal. Standard library; evaluator data only."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import json
from math import isfinite
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'kit' if (HERE/'kit/verify_native.py').is_file() else
                      HERE.parent/'experiments/shared/codex-236-atlas-native-start-kit'))
import verify_native as gate
from verify_native import need, digest, encode

METRICS = ('strict','tolerant','any_ever','any_final','lost_all')
N = 560


def event(record,strict,tolerant,first,last):
    """Turn checked local events into sets of literal predicates, not A/B policy slots."""
    task = record['task']
    atoms = [tuple(x) for x in task['predicates']]
    need(len(set(atoms))==len(atoms)==2 and digest(encode(sorted(atoms)))==task['semantic_id'],
         'wrong conjunction')
    need(len(first)==len(last)==2 and all(type(x) is bool for x in (strict,tolerant,*last)) and
         all((t is None and not ok) or (type(t) is int and 10<=t<=N and (t<N or ok))
             for t,ok in zip(first,last,strict=True)), 'impossible local event')
    placed = sorted(p for p,ok in zip(atoms,last,strict=True) if ok)
    return dict(semantic=task['semantic_id'],workspace=task['arena'],start=task['start_id'],
                group='shared' if record['layer']=='shared' else 'split',
                strict=strict,tolerant=tolerant,any_ever=any(first),any_final=bool(placed),
                lost_all=any(first) and not placed,placed=placed)


def measure(record,atoms,fingers,impact):
    """Independent evaluator streams. The strict and tolerant endpoints need not be nested."""
    objects = [name+'_1' for name in record['objects']]
    goal = record['task']['goal']
    need(len(set(objects))==len(objects)==5 and objects[2]=='plate_1' and
         goal in ('ap-br','ar-bp','ar-br') and (goal=='ar-br')==(record['layer']=='shared'), 'unexpected task')
    need(type(atoms) is dict and set(atoms)=={'ap','ar','bp','br'} and
         all(type(s) is str and re.fullmatch('[0-7]{560}',s) for s in atoms.values()), 'missing target ticks')
    need(type(fingers) is dict and set(fingers)==set(objects) and
         all(type(s) is str and re.fullmatch('[01]{560}',s) for s in fingers.values()), 'missing finger ticks')
    for obj,body in zip('ab',objects[:2],strict=True):
        for dest in 'pr':
            need(all((int(x)>>2)==int(y) for x,y in zip(atoms[obj+dest],fingers[body],strict=True)),
                 'conflicting finger bits')
    bystanders = set(objects[4:])|({'plate_1'} if goal=='ar-br' else set())
    need(type(impact) is dict and set(impact)==bystanders,'wrong collateral scope')
    contact_ticks = set()
    for name,body in impact.items():
        need(type(body) is dict and set(body)=={'contacts','max_mm','max_deg'} and
             type(body['contacts']) is str and re.fullmatch('[01]{560}',body['contacts']) and
             all(type(body[k]) in (int,float) and isfinite(body[k]) and body[k]>=0 for k in ('max_mm','max_deg'))
             and body['max_deg']<=180, 'missing or invalid impact data')
        need(all(f<=c for f,c in zip(fingers[name],body['contacts'],strict=True)), 'missing bystander contact')
        contact_ticks.update(i for i,c in enumerate(body['contacts']) if c=='1')
    minimal = len(contact_ticks)<=2 and all(max(b['max_mm'],b['max_deg'])<=10+1e-9 for b in impact.values())
    wanted = [atoms[k] for k in goal.split('-')]
    held = all(all(int(c)&1 for c in v[-10:]) for v in wanted)
    touched = {k for k,v in fingers.items() if '1' in v[-10:]}
    strict = held and not touched
    tolerant = held and touched.isdisjoint(objects[:2]) and minimal
    first = [v.find('3'*10)+10 if '3'*10 in v else None for v in wanted]
    return event(record,strict,tolerant,first,[v.endswith('3'*10) for v in wanted])


def breadth(rows):
    groups = defaultdict(dict)
    for row in rows:
        g = groups[row['semantic']]
        need(row['workspace'] not in g, 'repeated goal within a workspace')
        g[row['workspace']] = row
    need(groups, 'empty coverage panel')
    repeated = [list(g.values()) for g in groups.values() if len(g)>1]
    metrics = {}
    for k in METRICS:
        rates = [Fraction(sum(r[k] for r in g.values()),len(g)) for g in groups.values()]
        avg = sum(rates)/len(rates)
        counts = Counter('all' if all(r[k] for r in g) else 'some' if any(r[k] for r in g) else 'never'
                         for g in repeated)
        metrics[k] = dict(yes=sum(r[k] for r in rows),n=len(rows),unique=len(groups),at_least_once=sum(bool(x) for x in rates),
                          semantic_mean=dict(numerator=avg.numerator,denominator=avg.denominator),
                          repeated=dict(n=len(repeated),**{k:counts[k] for k in ('never','some','all')}))
    eligible = [g for g in repeated if all(r['placed'] for r in g)]
    same = sum(bool(set.intersection(*(set(r['placed']) for r in g))) for g in eligible)
    need(len(eligible)==metrics['any_final']['repeated']['all'],'different identity denominator')
    return dict(starts=len({r['start'] for r in rows}),metrics=metrics,
                common_placement=dict(eligible=len(eligible),same=same,different_only=len(eligible)-same))


def summary(events):
    return {name:breadth([r for r in events.values() if name=='all' or r['group']==name])
            for name in ('all','split','shared')}


def score(roster,ledger):
    need(type(ledger) is list and len(ledger)==len(roster)>0,'incomplete run')
    events = {}
    for row in ledger:
        need(type(row) is dict and set(row)=={'request','actual','atoms','fingers','impact'}, 'wrong record')
        k = row['request']
        need(type(k) is str and k in roster and k not in events,'unregistered or duplicate request')
        gate.admit(roster[k],row['actual'])
        events[k] = measure(roster[k],row['atoms'],row['fingers'],row['impact'])
    return summary(events)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('kit',type=Path)
    p.add_argument('--pin',required=True)
    p.add_argument('--ledger',type=Path,required=True)
    args = p.parse_args()
    roster = gate.verify(args.kit,args.pin)
    need(gate.load((args.kit/'index.json').read_bytes())['scorer']==digest(Path(__file__).read_bytes().replace(b'\r\n',b'\n')),
         'different scorer')
    print(json.dumps(score(roster,gate.load(args.ledger.read_bytes())),sort_keys=True,indent=2))
