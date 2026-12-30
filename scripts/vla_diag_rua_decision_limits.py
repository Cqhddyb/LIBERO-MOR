"""Earliest lost options and hindsight information limits on checked two-return RUA ledgers."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EXPERIMENT = HERE.parent/'experiments/shared/codex-323-rua-decision-limits'
sys.path[:0] = [str(HERE),str(EXPERIMENT)]
import vla_diag_rua_tabletop_participant as tabletop
from vla_diag_rua_tabletop_participant import fresh, v1, h, pin, need, wire
import vla_diag_rua_live_card as live
import audit300

VERSION = 'rua-first-lost-option-v1'
METRICS = live.ENDPOINTS
REASONS = ('no_path','first_invalid','first_closed','second_invalid','second_closed','finished')


def upper(pairs,keys):
    """Choose one first action per information class, in hindsight. Never call this a policy score."""
    groups = defaultdict(lambda:[0,0])
    for (wait,retry),key in zip(pairs,keys,strict=True):
        need(type(wait) is type(retry) is bool,'unobserved option')
        groups[key][0] += wait
        groups[key][1] += retry
    need(groups,'empty controls')
    return dict(classes=len(groups),wins=sum(max(v) for v in groups.values()))


def limits(pairs,text,rgb):
    n = len(pairs)
    constant = upper(pairs,[None]*n)
    a,b = zip(*pairs,strict=True)
    values = dict(wait=sum(a),retry=sum(b),positions=n,per_position=sum(x or y for x,y in pairs),
                  constant=constant,user_only=upper(pairs,text),images_only=upper(pairs,rgb),
                  joint=upper(pairs,zip(text,rgb,strict=True)))
    need(all(values['constant']['wins']<=values[k]['wins']<=values['joint']['wins']<=values['per_position']
             for k in ('user_only','images_only')),'nonmonotone information restriction')
    return values


def loss(options,first,second):
    """Rows = wait / retry. Columns = tray / basket. None denotes an unissued decision."""
    need(len(options)==2 and all(len(row)==2 and all(type(y) is bool for y in row) for row in options),
         'incomplete response surface')
    need(first in ('false','true','INVALID') and ((first=='INVALID' and second is None) or
         (first!='INVALID' and second in ('false','true','INVALID'))),'not a measured action trace')
    if not any(map(any,options)):
        return 'no_path'
    if first=='INVALID':
        return 'first_invalid'
    branch = options[int(first=='true')]
    if not any(branch):
        return 'first_closed'
    if second=='INVALID':
        return 'second_invalid'
    return 'finished' if branch[int(second=='true')] else 'second_closed'


def summarize(cells,metric):
    texts,views,pairs = [],[],[]
    counts = Counter()
    add = drop = off_route = 0
    for key,text,rgb,arms,values,observed in cells:
        _,initial,goal = key
        options = [[arms[h.route(initial,(retry,dest))[0]][metric] for dest in ('p','r')]
                   for retry in (False,True)]
        first = values[0]
        second = values[1] if len(values)==2 else None
        reason = loss(options,first,second)
        measured = observed is not None and observed[metric]
        need(type(measured) is bool and measured==(reason=='finished'),'different realized outcome')
        counts[reason] += 1
        target = int(goal[-1]=='r')
        requested = tuple(x[target] for x in options)
        texts.append(text)
        views.append(rgb)
        pairs.append(requested)
        # Do not invent a first action after INVALID. This is a reference, not a rescored run.
        fixed = first!='INVALID' and requested[int(first=='true')]
        add += fixed and not measured
        drop += measured and not fixed
        off_route += measured and (second=='true')!=bool(target)
    n = len(cells)
    opportunity = n-counts['no_path']
    after_first = counts['finished']+counts['second_invalid']+counts['second_closed']
    routed = counts['finished']+add-drop
    bounds = limits(pairs,texts,views)
    need(sum(counts.values())==n and opportunity==counts['first_invalid']+counts['first_closed']+after_first and
         0<=routed<=min(after_first,bounds['per_position']) and bounds['per_position']<=opportunity,
         'unreconciled control counts')
    return dict(partition={k:counts[k] for k in REASONS},any_arm=opportunity,after_first=after_first,
                off_route_success=off_route,requested_second=dict(fixed_first=routed,gains=add,losses=drop,
                bounds=bounds))


def diagnose(panel,rows,questions,bank):
    """The caller must first verify the original participant, host and registered denominator."""
    need(panel in ('dev','transfer','four-table-pilot') and
         len(rows)==(584 if panel=='transfer' else 16) and len(bank)==2*len(rows),'wrong panel')
    cells = []
    for j,(row,q) in enumerate(zip(rows,questions,strict=True)):
        reg,doc = row['registration'],row['receipt']
        key = q['slot'],q['initial'],q['goal']
        need(row['index']==q['index']==j+(16 if panel=='transfer' else 0) and
             all(reg[k]==q[k] for k in ('initial','objects','goal')) and fresh.api.verify(reg,doc) and
             doc['decisions'][0]['rgb']==q['rgb'] and doc['returns'][0]['end']['state']==q['handback'] and
             doc['decisions'][0]['question']==q['question'],'different inputs')
        offset = 4*(j//2)
        controls = bank[offset:offset+4]
        need(all(x['physical']['commands'][0]==q['prefix'] for x in controls),'different first tape')
        arms = fresh.control(q,row,controls)
        values = [x['value'] for x in doc['decisions']]
        cells.append((key,h.instruction(q['objects'],q['goal']),tuple(q['rgb']),arms,values,doc['outcome']))
    slots = {c[0][0] for c in cells}
    need(4*len(slots)==len(cells) and {c[0] for c in cells}==
         {(s,b,g) for s in slots for b in h.base.GOALS for g in h.base.GOALS},'missing crossing')
    grants = live.handbacks(rows)
    return dict(schema=VERSION,panel=panel,positions=len(rows),resets=len(slots),ledger=pin(rows),bank=pin(bank),
                invalid_first=grants['first_invalid'],invalid_second=grants['second_invalid'],
                outcomes={m:summarize(cells,m) for m in METRICS})


def classic(name,rows):
    need(name in ('dev','transfer'),'no scores for self-tests')
    roster = v1.p.public()
    need(pin(roster)==v1.ROSTER,'different original roster')
    start = 0 if name=='dev' else 16
    return diagnose(name,rows,roster[start:start+len(rows)],audit300.reference()[2*start:2*(start+len(rows))])


def external(doc,lock,seal,worker=None):
    need(pin(doc)==seal,'untrusted archive')
    plan,rows = doc['plan'],doc['records']
    if plan['schema']==tabletop.VERSION:
        base = tabletop.score(doc,lock,seal,worker)
        result = diagnose(plan['panel'],rows,[q for q,_,_ in tabletop.inputs()],
                          tabletop.panel.read(tabletop.panel.CONTROL/'pilot.json.gz'))
        totals = base['score']['total']
    else:
        need(worker is None and plan['panel'] in ('dev','transfer'),'unsupported panel or sidecar')
        base = live.card(doc,lock)
        result = classic(plan['panel'],rows)
        totals = {m:base['score']['outcomes'][m]['overall']['yes'] for m in METRICS}
    need(all(result['outcomes'][m]['partition']['finished']==totals[m] for m in METRICS),
         'unmatched original outcomes')
    return dict(result,plan=lock,seal=seal,host_report=pin(base))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cases = cli.add_mutually_exclusive_group(required=True)
    cases.add_argument('--example',action='store_true')
    cases.add_argument('--ledger',type=Path)
    cli.add_argument('--plan')
    cli.add_argument('--seal')
    cli.add_argument('--worker',type=Path)
    cli.add_argument('--worker-seal')
    args = cli.parse_args()
    if args.example:
        need(not any((args.plan,args.seal,args.worker,args.worker_seal)),'unexpected example inputs')
        import recount323
        result = recount323.verify()
    else:
        need(args.plan and args.seal and (args.worker is None)==(args.worker_seal is None),'missing seal')
        worker = tabletop.archive(args.worker) if args.worker else None
        need(worker is None or pin(worker)==args.worker_seal,'worker drift')
        result = external(tabletop.archive(args.ledger),args.plan,args.seal,worker)
    print(wire.encode(result).decode())


if __name__=='__main__':
    main()
