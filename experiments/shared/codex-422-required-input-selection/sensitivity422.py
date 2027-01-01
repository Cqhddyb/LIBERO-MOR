"""Profile-specific decisions and single-candidate deletion. No simulation or model calls."""
import argparse
from fractions import Fraction
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-421-core-held-task-selection'))
from recount421 import inputs,choice,r,need


def omit(data,flags,name):
    episodes,policies,receipts,(sizes,lock,live) = data
    need(flags.get(name) is True,'cannot remove absent or disallowed participant')
    def kept(table):
        need(name in table,'unmatched cohort')
        return {k:v for k,v in table.items() if k!=name}
    return choice.analyze(episodes,kept(policies),kept(receipts),(sizes,kept(lock),kept(live)),language=kept(flags))


def extrema(values):
    need(bool(values),'no decisions')
    d = {k:Fraction(v) for k,v in values.items()}
    lo,hi = min(d.values()),max(d.values())
    return dict(min=str(lo),max=str(hi),min_when_missing=sorted(k for k,v in d.items() if v==lo),
                max_when_missing=sorted(k for k,v in d.items() if v==hi),positive=sum(v>0 for v in d.values()),
                zero=sum(v==0 for v in d.values()),negative=sum(v<0 for v in d.values()))


def sensitivity(panel,removed):
    ids = panel['candidates']
    if len(ids)<3:
        return dict(status='insufficient_candidates')
    decisions = {}
    for key in ids:
        one = removed[key]
        need(set(one['candidates'])==set(ids)-{key} and one['scheduled']==panel['scheduled'] and
             one['task']['status']=='evaluated','unexpected candidate or held denominator')
        decisions[key] = {k:v['expected'] for k,v in one['task']['totals'].items()}
    bounds = {}
    for ref in ('matched','global_clean'):
        bounds[ref] = extrema({k:Fraction(t['condition'])-Fraction(t[ref]) for k,t in decisions.items()})
    return dict(status='evaluated',if_absent=decisions,versus=bounds)


def build():
    data,flags = inputs(True)
    initial = dict(choice.analyze(*data),manifest=r.joint.IDENTITY,ledger=r.LEDGER)
    need(r.pin(initial)=='4d48124017d47253de261d1e55d6dcf18f8b23811f1cb7747e2deaf2378a0ae4' and
         r.encode(initial)+b'\n'==(HERE.parent/'codex-421-core-held-task-selection/folds.json').read_bytes().replace(b'\r\n',b'\n'),
         'unconstrained result changed')
    report = dict(choice.analyze(*data,language=flags),manifest=r.joint.IDENTITY,ledger=r.LEDGER)
    deletions = {m:omit(data,flags,m) for m in flags if flags[m]}
    checks = {k:sensitivity(p,{m:v['panels'][k] for m,v in deletions.items()}) for k,p in report['panels'].items()}
    return dict(reference=r.pin(initial),profile=report,leave_one_out=checks)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--new',action='store_true')
    args = cli.parse_args()
    result = build()
    dest = HERE/'profile.json'
    raw = r.encode(result)+b'\n'
    if args.new:
        with dest.open('xb') as out:
            out.write(raw)
    else:
        need(dest.read_bytes().replace(b'\r\n',b'\n')==raw,'sensitivity results changed')
    print('probe | versus matched: min, max, +/0/- | versus general: min, max, +/0/-')
    for k,v in result['leave_one_out'].items():
        print(k,*[(a['min'],a['max'],a['positive'],a['zero'],a['negative']) for a in v['versus'].values()])
    print('canonical',r.pin(result))
