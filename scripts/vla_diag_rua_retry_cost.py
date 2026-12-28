"""Attribute retry queries to measured gains and losses versus HOLD. No policy or simulator dependencies."""
import argparse
from itertools import accumulate
import json
from pathlib import Path
import sys

if __package__:
    from . import vla_diag_rua_crossover as forks
else:
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import vla_diag_rua_crossover as forks

need = forks.need
VERSION = 'rua-retry-cost-v1'
CELLS = ('neither','rescued','lost','kept')


def freeze(plan,choices):
    """Bind all choices before joining physical results; never substitute HOLD for an invalid reply."""
    roster = forks.register(plan)[0]
    keys = {r['parent'] for r in plan['anchors']}
    need(type(choices) is dict and choices,'expected a map of menu labels to complete decision maps')
    for label,menu in choices.items():
        need(type(label) is str and label and type(menu) is dict and menu.keys()==keys and
             all(word in (*forks.RELATIVE,'invalid') for word in menu.values()),'missing or unknown choice')
    return forks.digest([VERSION,roster,choices])


def frontier(out,metric):
    # At most one extra win per return. To beat HOLD, sort the cheapest rescue at each rescuable failure.
    cheapest = {key:min((r[a]['calls'] for a in forks.ARMS if r[a][metric]),default=None) for key,r in out.items()}
    fixed = sum(c==0 for c in cheapest.values())
    costs = sorted(c for c in cheapest.values() if c is not None and c>0)
    points = [dict(wins=fixed+i,calls=v) for i,v in enumerate(accumulate(costs,initial=0))]
    return cheapest,points


def account(out,metric,choices,cheapest,points):
    if 'invalid' in choices.values():
        return None
    cells = {k:dict(returns=0,retries=0,calls=0) for k in CELLS}
    costs = {arm:dict(returns=0,calls=0) for arm in forks.ARMS}
    preserve = missed = impossible = 0
    for k,r in out.items():
        arm = forks.resolve(r,choices[k])
        hold,selected = r['hold'][metric],r[arm][metric]
        calls = r[arm]['calls']
        cell = cells[CELLS[2*int(hold)+int(selected)]]
        cell['returns'] += 1
        cell['retries'] += int(arm!='hold')
        cell['calls'] += calls
        costs[arm]['returns'] += 1
        costs[arm]['calls'] += calls
        if selected:
            preserve += cheapest[k]
        elif not hold:
            if cheapest[k] is None:
                impossible += 1
            else:
                missed += 1
    wins = cells['kept']['returns']+cells['rescued']['returns']
    spent = sum(d['calls'] for d in cells.values())
    minimum = min(p['calls'] for p in points if p['wins']>=wins)
    best = max(p['wins'] for p in points if p['calls']<=spent)
    need(minimum<=preserve<=cells['rescued']['calls']<=spent and wins<=best and
         impossible+missed==cells['neither']['returns'] and sum(d['calls'] for d in costs.values())==spent,
         'inconsistent retrospective cost')
    return dict(wins=wins,calls=spent,vs_hold=cells,by_skill=costs,missed_rescue=missed,
                no_successful_branch=impossible,oracle_calls_preserve_wins=preserve,
                oracle_calls_match_count=minimum,oracle_wins_at_spent_calls=best)


def score(plan,choices,pin,rows):
    need(freeze(plan,choices)==pin,'unbound choices or changed plan')
    out = forks.results(plan,forks.digest(plan),rows)
    result = dict(schema=VERSION,pin=pin,returns=len(out),
                  invalid_by_menu={k:sum(v=='invalid' for v in m.values()) for k,m in choices.items()},
                  branches=forks.digest(sorted(rows,key=lambda r:r['key'])))
    fixed = {k:dict.fromkeys(out,k) for k in forks.RELATIVE}
    for metric in forks.METRICS:
        cheapest,points = frontier(out,metric)
        def table(menus):
            return {k:account(out,metric,m,cheapest,points) for k,m in menus.items()}
        result[metric] = dict(oracle_minimum_calls=points,fixed=table(fixed),menus=table(choices))
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='mode',required=True)
    for mode in ('freeze','score'):
        ap = sub.add_parser(mode)
        ap.add_argument('directory',type=Path)
        if mode=='score':
            ap.add_argument('--pin',required=True)
    args = parser.parse_args()
    try:
        plan,choices = [forks.read(args.directory/(k+'.json')) for k in ('plan','choices')]
        if args.mode=='freeze':
            print(freeze(plan,choices))
        else:
            report = score(plan,choices,args.pin,forks.read(args.directory/'branches.json'))
            print(json.dumps(report,sort_keys=True,indent=2))
    except (OSError,TypeError,ValueError) as error:
        parser.error(str(error))
