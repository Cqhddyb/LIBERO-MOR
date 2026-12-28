"""Independent dynamic program on measured alternatives. No scorer, worker or simulator imports."""
import hashlib
import json
from pathlib import Path
import sys


def need(test):
    if not test:
        raise ValueError('retry cost recount disagrees')


def digest(obj):
    return hashlib.sha256(json.dumps(obj,allow_nan=False,separators=(',',':'),sort_keys=True).encode()).hexdigest()


def dynamic(bank,must_keep=frozenset()):
    """Minimum calls for exactly k wins, with optional state-specific success constraints."""
    need(set(must_keep)<=bank.keys())
    best = {0:0}
    for k,alternatives in bank.items():
        next_cost = {}
        for wins,spent in best.items():
            for ok,cost in alternatives.values():
                if not ok and k in must_keep:
                    continue
                n = wins+int(ok)
                next_cost[n] = min(next_cost.get(n,spent+cost),spent+cost)
        best = next_cost
    return best


def verify(plan,choices,rows,report):
    need(report['pin']==digest(['rua-retry-cost-v1',digest(plan),choices]) and
         report['branches']==digest(sorted(rows,key=lambda r:r['key'])))
    sources = {a['parent']:a['source'] for a in plan['anchors']}
    need(len(rows)==3*len(sources)==3*report['returns'] and set(sources.values())<={'a','b'})
    for metric in ('strict','supported'):
        bank = {k:{} for k in sources}
        for r in rows:
            arms = bank[r['parent']]
            need(r['arm'] not in arms and type(r['contact']) is bool and len(r['window'])==10)
            ok = not r['contact'] and all((int(v)&1 if metric=='strict' else v=='3') for v in r['window'])
            arms[r['arm']] = ok,r['calls']
        need(all(set(r)=={'hold','a','b'} for r in bank.values()))
        dp = dynamic(bank)
        hold = sum(v['hold'][0] for v in bank.values())
        need(report[metric]['oracle_minimum_calls']==[dict(wins=k,calls=min(v for n,v in dp.items() if n>=k))
                                                       for k in range(hold,max(dp)+1)])
        rules = {k:dict.fromkeys(sources,k) for k in ('hold','same','switch')}
        for group,maps in [('fixed',rules),('menus',choices)]:
            need(report[metric][group].keys()==maps.keys())
            for label,words in maps.items():
                row = report[metric][group][label]
                need(words.keys()==sources.keys())
                invalid = sum(w=='invalid' for w in words.values())
                if group=='menus':
                    need(report['invalid_by_menu'][label]==invalid)
                if invalid:
                    need(row is None)
                    continue
                selected = {}
                for k,w in words.items():
                    src = sources[k]
                    selected[k] = {'hold':'hold','same':src,'switch':{'a':'b','b':'a'}[src]}[w]
                kept = {k for k,arm in selected.items() if bank[k][arm][0]}
                spent = sum(bank[k][arm][1] for k,arm in selected.items())
                need((row['wins'],row['calls'])==(len(kept),spent))
                need(row['oracle_calls_preserve_wins']==min(dynamic(bank,kept).values()))
                need(row['oracle_calls_match_count']==min(v for n,v in dp.items() if n>=len(kept)))
                need(row['oracle_wins_at_spent_calls']==max(n for n,v in dp.items() if v<=spent))
                groups = {name:[] for name in ('kept','lost','rescued','neither')}
                missed = impossible = 0
                for k,arm in selected.items():
                    if bank[k]['hold'][0]:
                        which = 'kept' if k in kept else 'lost'
                    elif k in kept:
                        which = 'rescued'
                    else:
                        which = 'neither'
                        if any(v[0] for v in bank[k].values()):
                            missed += 1
                        else:
                            impossible += 1
                    groups[which].append(bank[k][arm][1])
                need(row['missed_rescue']==missed and row['no_successful_branch']==impossible)
                need(row['vs_hold']=={k:dict(returns=len(v),calls=sum(v),retries=sum(c>0 for c in v))
                                      for k,v in groups.items()})
                for key in ('hold','a','b'):
                    values = [bank[k][arm][1] for k,arm in selected.items() if arm==key]
                    need(row['by_skill'][key]==dict(returns=len(values),calls=sum(values)))
    return digest(report)


if __name__=='__main__':
    print(verify(*(json.loads((Path(sys.argv[1])/(name+'.json')).read_bytes())
                   for name in ('plan','choices','branches','expected'))))
