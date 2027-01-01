"""Within one physical reset, which requested behaviors appeared anywhere in the measured set?"""
import argparse
from itertools import permutations
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import vla_diag_rua as app
from vla_diag_pair_host import pairs
from vla_diag_rua import canonical,digest,need,read,save

VERSION = 'matched-strict-relabeling-v1'
SIZES = dict(mover=2,order=2,reference=2,contacts=4)


def matrix(values):
    """values[trajectory] is the unique command it satisfied, or None. Rows are NOT extra runs."""
    n = len(values)
    need(n in (2,4) and all(x is None or type(x) is int and 0<=x<n for x in values),'nonexclusive or invalid result')
    return [[value==goal for goal in range(n)] for value in values]


def evaluate(cells, order):
    # order[i] is the trajectory assigned to goal i. No reuse of a trajectory.
    return [cells[trial][goal] for goal,trial in enumerate(order)]


def movement(old,new):
    gain = sum(b and not a for a,b in zip(old,new,strict=True))
    loss = sum(a and not b for a,b in zip(old,new,strict=True))
    return dict(hits=sum(new),gained=gain,lost=loss,all_correct=all(new))


def audit_axis(axis,groups):
    need(axis in SIZES and groups and all(len(v)==SIZES[axis] for v in groups.values()),'wrong axis or group size')
    n = SIZES[axis]
    options = list(permutations(range(n)))
    cells = {k:matrix(v) for k,v in groups.items()}
    scores = {k:[sum(evaluate(m,p)) for p in options] for k,m in cells.items()}
    totals = [sum(v[i] for v in scores.values()) for i in range(len(options))]
    fixed = totals.index(max(totals))
    rows = []
    for k in sorted(groups):
        m,v = cells[k],scores[k]
        own = evaluate(m,options[0])
        covered = [any(col) for col in zip(*m,strict=True)]
        other = sum(a and not b for a,b in zip(covered,own,strict=True))
        need(max(v)==sum(covered)==sum(own)+other,'coverage/matching disagreement')
        def apply(i):
            return dict(mapping=list(options[i]),**movement(own,evaluate(m,options[i])))
        loo = None
        if len(groups)>1:
            outside = [x-y for x,y in zip(totals,v,strict=True)]
            loo = apply(outside.index(max(outside)))
        rows.append(dict(group=k,completed=list(groups[k]),strict=sum(own),all_strict=all(own),
                         other_only=other,absent=n-sum(covered),off_target=sum(sum(row) for row in m)-sum(own),
                         no_match=sum(not any(row) for row in m),within=apply(v.index(max(v))),
                         shared=apply(fixed),leave_one_out=loo))
    def combined(name):
        if rows[0][name] is None:
            return None
        return {key:sum(x[name][key] for x in rows) for key in ('hits','gained','lost','all_correct')}
    counts = {key:sum(x[key] for x in rows) for key in ('strict','all_strict','other_only','absent','off_target','no_match')}
    req = n*len(rows)
    need(counts['strict']+counts['other_only']+counts['absent']==req==
         counts['strict']+counts['off_target']+counts['no_match'],'different instruction and trajectory counts')
    return dict(requests=req,starts=len(rows),**counts,within=combined('within'),shared=combined('shared'),
                mapping=list(options[fixed]),leave_one_out=combined('leave_one_out'),rows=rows)


def verified(cat,expected,plan,pin,ev,seal):
    """Require native qualification, then independently cross the same signals with all strict predicates."""
    panel = app.route(plan,pin)
    need(expected==panel, 'mixed panels')
    native = app.HOSTS[panel].verify(cat,plan,pin,ev,seal)
    starts = pairs.select(cat,plan['ids'])
    contact = panel=='contacts'
    records = ev['records'] if contact else ev['ledger']['records']
    rows = native['rows'] if contact else native['report']['rows']
    lookup = {s['id']:s for s in starts}
    result = {}
    for r,row in zip(records,rows,strict=True):
        b = r['binding']
        group,role = (b['quartet'],b['role']) if contact else (b['pair'],b['side'])
        s = lookup[group]
        axis = 'contacts' if contact else s['axis']
        if contact:
            judge = lambda i:app.contacts.task.score(r['signals'],i)['strict']
            strict,completed = row['grade']['strict'],row['grade']['completed']
        else:
            judge = lambda i:pairs.judge(s,i,r['signals'])[0]['strict']
            strict,completed = row['assigned']['strict'],row['completed']
        matches = [i for i in range(SIZES[axis]) if judge(i)]
        need(row['key']==b['key'] and b['screen']==digest(s['screen']) and
             matches==([] if completed is None else [completed]) and strict==(completed==role),
             'mismatched reset, evidence or native judgment')
        outcomes = result.setdefault(axis,{}).setdefault(group,[])
        need(role==len(outcomes),'wrong trajectory position')
        outcomes.append(completed)
    return dict(panel=panel,actor=digest(plan['actor']),pin=pin,seal=seal,native=digest(native),groups=result)


def combine(parts):
    need(parts and len({(p['actor'],p['panel']) for p in parts})==1, 'mixed actor or protocol')
    groups,used = {},set()
    for p in parts:
        for axis,values in p['groups'].items():
            need(values and not used.intersection(values),'repeated reset')
            groups.setdefault(axis,{}).update(values)
            used.update(values)
    need(used,'empty panel')
    return dict(protocol=VERSION,panel=parts[0]['panel'],actor=parts[0]['actor'],certified=False,
                evidence='within_reset_rejudgment',new_rollouts=0,
                sources=[{k:p[k] for k in ('pin','seal','native')} for p in parts],
                axes={axis:audit_axis(axis,v) for axis,v in sorted(groups.items())})


def summary(report):
    return {k:{key:v for key,v in a.items() if key!='rows'} for k,a in report['axes'].items()}


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--pairs-zip',type=Path)
    cli.add_argument('--batch',metavar=('PLAN','PIN','EVIDENCE','SEAL'),nargs=4,action='append',required=True)
    cli.add_argument('--out',type=Path)
    opt = cli.parse_args()
    kind = app.route(read(Path(opt.batch[0][0])),opt.batch[0][1])
    catalog = app.catalog(kind,opt.pairs_zip)
    pieces = [verified(catalog,kind,read(Path(p)),pin,read(Path(e)),seal) for p,pin,e,seal in opt.batch]
    report = combine(pieces)
    if opt.out:
        save(opt.out,report)
    print(canonical(dict(digest=digest(report),axes=summary(report),new_rollouts=0)))
