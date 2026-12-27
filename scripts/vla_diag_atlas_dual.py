"""Two-object progress under simultaneous goals. This auxiliary trace does not redefine strict SR."""
from __future__ import annotations

from collections import defaultdict
import re

from vla_diag_atlas_language import ATOMS
from vla_diag_atlas_metrics import need
from vla_diag_atlas_session import terminal_readout

GOALS = ('ap-br','ar-bp')


def streak(flags):
    length = 0
    for tick,flag in enumerate(flags,1):
        length = length+1 if flag else 0
        if length==10:
            return tick
    return None


def audit_progress(physical, goal, budget):
    """Bits per atom: 1 = native predicate, 2 = direct receiver contact, 4 = finger on this object."""
    need(goal in GOALS and type(budget) is int and budget>=12, 'expected a complete dual trial')
    record = physical['dual']
    need(set(record)=={'atoms','prefix12'} and re.fullmatch('[0-9a-f]{64}',record['prefix12']), 'prefix evidence')
    codes = record['atoms']
    need(set(codes)==set(ATOMS) and all(type(x) is str and len(x)==budget and re.fullmatch('[0-7]+',x)
                                      for x in codes.values()), 'missing or invalid atom trace')
    for left,right in (('ap','ar'),('bp','br')):
        need(all((int(a)^int(b))&4==0 for a,b in zip(codes[left],codes[right],strict=True)),
             'finger contact depends on destination')
    window = [[int(codes[a][i])&3 for a in ATOMS] for i in range(-10,0)]
    expected = terminal_readout(window,None)
    need(expected==physical['endpoint'], 'per-atom terminal window drift')
    wanted = goal.split('-')
    opposite = [a for a in ATOMS if a not in wanted]
    term = physical['process']['terminal']
    native = [all(int(codes[a][i])&1 for a in wanted) for i in range(budget)]
    need(term['goal_first']==next((t for t,v in enumerate(native,1) if v),None) and
         term['goal_maintained'] is all(native[-10:]),'native conjunction mismatch')
    need(not term['strict'] or all(int(codes[a][i])&4==0 for a in wanted for i in range(-10,0)),
         'strict with target finger contact')
    first = {a:streak(x=='3' for x in codes[a]) for a in ATOMS}
    terminal = {a:codes[a].endswith('3'*10) for a in ATOMS}
    together = streak(all(codes[a][i]=='3' for a in wanted) for i in range(budget))
    seen = [first[a] is not None for a in wanted]
    return dict(first=first,terminal=terminal,first_joint=together,any_local=any(seen),both_local=all(seen),
                joint_local=together is not None,separate_only=all(seen) and together is None,
                final_local=sum(terminal[a] for a in wanted),
                final_predicates=sum(expected['predicates'][a] for a in wanted),
                final_supported=sum(expected['supported'][a] for a in wanted),
                reversed_supported=all(expected['supported'][a] for a in opposite),
                reversed_local=all(terminal[a] for a in opposite))


def rate(flags):
    values = list(flags)
    need(all(type(v) is bool for v in values), 'unjudged flag')
    return dict(n=sum(values),d=len(values),rate=sum(values)/len(values) if values else None)


def paired_card(roster,physical,budget):
    """Require both directions at exactly the same handover. Never assume a temporal task order."""
    need(set(roster)==set(physical) and roster, 'unmatched requests')
    pairs = defaultdict(dict)
    progress,parts = [],[]
    for rid,r in roster.items():
        goal = r['goal']
        pair = pairs[r['scene_id'],r['init'],r['handover']]
        need(goal in GOALS and goal not in pair, 'duplicate or non-conjunctive task')
        p = physical[rid]
        pair[goal] = p
        stats = audit_progress(p,goal,budget)
        progress.append(stats)
        for atom in goal.split('-'):
            parts.append(dict(atom=atom,first=stats['first'][atom],retained=stats['terminal'][atom],
                              supported=p['endpoint']['supported'][atom],predicate=p['endpoint']['predicates'][atom]))
    need(all(set(r)==set(GOALS) for r in pairs.values()), 'missing reversed assignment')
    def component(rows):
        return dict(ever=rate(r['first'] is not None for r in rows),
                    final=rate(r['retained'] for r in rows),
                    lost=rate(not r['retained'] for r in rows if r['first'] is not None),
                    predicate=rate(r['predicate'] for r in rows),supported=rate(r['supported'] for r in rows))
    outcomes = {k:rate(x[k] for x in progress) for k in ('any_local','both_local','joint_local','separate_only',
                                                         'reversed_supported','reversed_local')}
    for k in ('final_local','final_predicates','final_supported'):
        outcomes[k] = [sum(row[k]==n for row in progress) for n in range(3)]
    order = [(p[GOALS[0]],p[GOALS[1]]) for p in pairs.values()]
    return dict(episodes=outcomes,components=component(parts),
                by_atom={a:component([r for r in parts if r['atom']==a]) for a in ATOMS},
                pairs=dict(both_strict=rate(all(p['process']['terminal']['strict'] for p in pair) for pair in order),
                           either_strict=rate(any(p['process']['terminal']['strict'] for p in pair) for pair in order),
                           same_first_12=rate(a['dual']['prefix12']==b['dual']['prefix12'] for a,b in order),
                           same_commands=rate(a['commands_sha256']==b['commands_sha256'] for a,b in order)))
