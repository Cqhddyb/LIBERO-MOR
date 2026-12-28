"""Is the same retry budget routed to more useful hand-backs? Standard library, no inference."""
import argparse
from collections import Counter,defaultdict
from fractions import Fraction
import json
from pathlib import Path
import sys

if __package__:
    from . import vla_diag_rua_retry_cost as cost
else:
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import vla_diag_rua_retry_cost as cost

forks,need = cost.forks,cost.need
SCHEMA = 'rua-local-allocation-v1'
MEASURES = ('successes','rescued','lost')


def freeze(plan,starts,instructions,choices):
    pairs = forks.register_starts(plan,starts)
    routes = cost.freeze(plan,choices)
    need(type(instructions) is dict and set(instructions)=={a['parent'] for a in plan['anchors']} and
         all(type(s) is str and s.strip() for s in instructions.values()),'incomplete instruction ledger')
    need(all(instructions[s['a']]==instructions[s['b']] for s in starts),'different requests at one start')
    return forks.digest([SCHEMA,pairs,routes,instructions])


def strata(starts,instructions):
    repeat = defaultdict(list)
    for unit in starts:
        for arm in forks.POLICIES:
            k = unit[arm]
            repeat[arm,instructions[k]].append(k)
    return dict(source_instruction=list(repeat.values()),within_start=[[s['a'],s['b']] for s in starts])


def profile(groups,actions):
    changing = [g for g in groups if len({actions[k] for k in g})>1]
    n = sum(map(len,groups))
    exposed = sum(map(len,changing))
    desc = dict(groups=len(groups),singletons=sum(len(g)==1 for g in groups),
                variable_groups=len(changing),variable_returns=exposed,fixed_returns=n-exposed)
    return desc,changing


def fraction(x):
    return [x.numerator,x.denominator]


def contrast(groups,changing,out,actions,metric):
    def outcomes(k,arm):
        observed,baseline = out[k][arm][metric],out[k]['hold'][metric]
        return int(observed),int(observed and not baseline),int(not observed and baseline)
    def compare(cells):
        observed = Counter()
        expected = Counter()
        for g in cells:
            counts = Counter(actions[k] for k in g)
            for k in g:
                observed.update(dict(zip(MEASURES,outcomes(k,actions[k]),strict=True)))
                # Every destination in g receives arm with probability count(arm)/len(g).
                for arm,n in counts.items():
                    for f,v in zip(MEASURES,outcomes(k,arm),strict=True):
                        expected[f] += Fraction(n*v,len(g))
        summary = {}
        for f in MEASURES:
            summary[f] = dict(observed=observed[f],uniform=fraction(expected[f]),
                              excess=fraction(observed[f]-expected[f]) if changing else None)
        need(observed['successes']-expected['successes']==observed['rescued']-expected['rescued']-
             observed['lost']+expected['lost'],'inconsistent rescue accounting')
        return summary
    all_rows = compare(groups)
    subset = compare(changing) if changing else None
    need(not subset or all(all_rows[f]['excess']==subset[f]['excess'] for f in MEASURES),
         'constant assignments changed the comparison')
    return dict(all=all_rows,variable=subset)


def report(plan,starts,instructions,choices,*,pin=None,rows=None):
    tag = freeze(plan,starts,instructions,choices)
    need((rows is None and pin is None) or (rows is not None and pin==tag),'not the frozen routing panel')
    out = None if rows is None else forks.results(plan,forks.digest(plan),rows)
    prices = {k:1+279//p['chunk'] for k,p in plan['policies'].items()}
    prices['hold'] = 0
    anchors = {a['parent']:a for a in plan['anchors']}
    groups = strata(starts,instructions)
    result = dict(schema=SCHEMA,pin=tag,starts=len(starts),returns=len(anchors),
                  branches=None if out is None else forks.digest(sorted(rows,key=lambda row:row['key'])),menus={})
    for label,rule in choices.items():
        invalid = sum(v=='invalid' for v in rule.values())
        if invalid:
            result['menus'][label] = dict(invalid=invalid,allocation=None,calls=None,controls=None)
            continue
        # Resolve on the ORIGINAL history, before the allocation is held fixed or permuted.
        actions = {k:forks.resolve(anchors[k],v) for k,v in rule.items()}
        counts = Counter(actions.values())
        calls = sum(counts[a]*prices[a] for a in forks.ARMS)
        controls = {}
        for name,partition in groups.items():
            desc,changing = profile(partition,actions)
            effects = None
            if out is not None:
                effects = {m:contrast(partition,changing,out,actions,m) for m in forks.METRICS}
                need(calls==sum(out[k][a]['calls'] for k,a in actions.items()),'changed call price')
            controls[name] = dict(**desc,effects=effects)
        result['menus'][label] = dict(invalid=0,allocation={k:counts[k] for k in forks.ARMS},calls=calls,
                                     controls=controls)
    return result


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest='mode',required=True)
    for verb in ('freeze','score'):
        p = modes.add_parser(verb)
        p.add_argument('directory',type=Path)
        if verb=='score':
            p.add_argument('--pin',required=True)
    args = cli.parse_args()
    try:
        docs = [forks.read(args.directory/(k+'.json')) for k in ('plan','starts','instructions','choices')]
        if args.mode=='freeze':
            result = report(*docs)
        else:
            need(freeze(*docs)==args.pin,'changed plan, choices, assignments or instructions')
            result = report(*docs,pin=args.pin,rows=forks.read(args.directory/'branches.json'))
        print(json.dumps(result,sort_keys=True,indent=2,allow_nan=False))
    except (KeyError,ValueError,TypeError,OSError) as error:
        cli.error(str(error))
