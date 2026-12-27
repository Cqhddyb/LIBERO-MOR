"""Independent recount of compact, evaluator-only drawer and stove event tapes.

The two goal bits always mean drawer and knob, irrespective of instruction order.
Movement is not inferred from touch; touching a handle is not completing a goal.
"""
from __future__ import annotations

from itertools import groupby
from math import isfinite

from vla_diag_atlas_articulation import LEVELS,axis,require


def first(bits,length):
    count = 0
    for tick,hit in enumerate(bits,1):
        count = count+1 if hit else 0
        if count==length:
            return tick
    return None


def temporal(pair,actions,truth,*,horizon):
    """Reconstruct AT03a from thresholded truth without privileged joint coordinates."""
    a,b = pair
    actions = tuple(actions)
    require(axis(a)!=3 and axis(b)==3 and actions in ((a,),(b,),(a,b),(b,a)), 'inapplicable instruction')
    require(type(horizon) is int and horizon>=10 and isinstance(truth,str) and len(truth)==horizon
            and set(truth)<=set('0123'),'incomplete joint tape')
    component = {op:[bool(int(x)&mask) for x in truth] for op,mask in [(a,1),(b,2)]}
    hits = {op:first(component[op],3) for op in actions}
    all_met = [all(col) for col in zip(*(component[op] for op in actions),strict=True)]
    terminal = all(all_met[-10:])
    ever = first(all_met,10)
    order = None
    if len(actions)==2:
        t,u = (hits[op] for op in actions)
        order = ('missing' if t is None or u is None else 'simultaneous' if t==u else
                 'in_order' if t<u else 'reversed')
    return dict(terminal=terminal,first_stable=hits,order=order,held_then_lost=ever is not None and not terminal,
                requested_sequence=terminal and order in (None,'in_order'))


def run_counts(bits):
    return dict(ticks=sum(bits),first=first(bits,1),longest=max((sum(1 for _ in run)
                for positive,run in groupby(bits) if positive),default=0))


def score(pair,actions,evidence,*,horizon):
    """Add contacts on moving subtrees, transient control excursions and bystander effects."""
    result = temporal(pair,actions,evidence['truth'],horizon=horizon)
    require(set(evidence)=={'truth','contact','unrequested','max_mm','max_deg'},'unexpected event channel')
    controls = (*LEVELS,'knob')
    remaining = {name for k,name in enumerate(controls) if k not in {axis(op) for op in actions}}
    extra = evidence['unrequested']
    require(set(extra)==remaining and all(type(v) is float and isfinite(v) and v>=0 for v in
            [*extra.values(),evidence['max_mm'],evidence['max_deg']]) and evidence['max_deg']<=180.000001,
            'incomplete collateral measurements')
    result.update(unrequested_excursions=extra,
                  disturbed=sorted(k for k,v in extra.items() if v>(.1 if k=='knob' else .01)))
    contact = evidence['contact']
    require(isinstance(contact,str) and len(contact)==horizon and set(contact)<=set('0123456789abcdefghijklmnopqrstuv'),
            'incomplete five-bit contact tape')
    counts = {key:run_counts([bool(int(v,32)&(1<<k)) for v in contact])
              for k,key in enumerate((*controls,'bystander'))}
    minimal = counts['bystander']['ticks']<=2 and evidence['max_mm']<=10+1e-9 and evidence['max_deg']<=10+1e-9
    return dict(task=result,contacts=counts,bystander_minimal=minimal)
