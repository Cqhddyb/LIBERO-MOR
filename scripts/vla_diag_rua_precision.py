"""Recount matched fixed-command replays. Does not run or certify a simulator."""
from __future__ import annotations

from collections import Counter
import math

import vla_diag_rua_followup as follow
from vla_diag_rua_followup import need

HORIZON = 280
CUT = 120
SCALES = {'q127':127,'q7':7}


def uint(x,cap):
    return type(x) is int and 0 <= x <= cap


def finite(x):
    return type(x) in (int,float) and math.isfinite(x) and x >= 0


def channel(mode,wire,change):
    """Signed zero is a byte difference, not a numeric or physical onset."""
    length = HORIZON-CUT
    need(set(change)=={'different_states','different_end','first_state'} and
         uint(change['different_states'],length) and type(change['different_end']) is bool,'state stream')
    if mode=='f32':
        need(wire is None and change==dict(different_states=0,different_end=False,first_state=None),
             'failed identity check')
        return
    need(mode in SCALES and type(wire) is dict and set(wire)=={'first','first_wire','changed_ticks',
         'changed_values','signed_zero','squared','max_abs'},'unknown transport')
    first,byte,state = wire['first'],wire['first_wire'],change['first_state']
    ticks,n,z = wire['changed_ticks'],wire['changed_values'],wire['signed_zero']
    for point in [first,byte,state]:
        need(point is None or type(point) is int and CUT < point <= HORIZON,'prefix alteration')
    need(uint(ticks,length) and uint(n,6*ticks) and n>=ticks and uint(z,6*length-n) and
         (byte is None)==(n+z==0) and (first is None)==(n==0),'transport counts')
    need((z or byte==first) and (first is None or byte<=first and ticks<=HORIZON-first+1) and
         (byte is None or n+z<=6*(HORIZON-byte+1)),'numeric vs byte onset')
    peak,ss = wire['max_abs'],wire['squared']
    need(finite(peak) and finite(ss) and (peak==0)==(ss==0)==(n==0) and peak<=.5/SCALES[mode]+1e-7 and
         peak**2<=ss+1e-14 and ss<=n*peak**2+1e-12,'impossible residual')
    count,end = change['different_states'],change['different_end']
    need((state is None)==(count==0) and (not end or count) and
         (state is None or first is not None and first<=state and count<=HORIZON-state+int(end)
          and (not end or state==HORIZON or count>=2)), 'state before numeric change or impossible count')


def events(proc):
    """Validate a single-object Atlas readout. Do not infer an unobserved hold."""
    need(proc['protocol']=='atlas-process-v1' and len(proc['stable_grips'])==1,'single-target record required')
    t,quality,side = proc['terminal'],proc['quality'],proc['collateral']
    hold = {k:t[k] for k in follow.FIELDS}
    status = follow.classify(hold,HORIZON)
    target,grips = next(iter(proc['stable_grips'].items()))
    close = proc['close_segments']
    for series in (grips,close):
        need(type(series) is list and series==sorted(set(series)) and
             all(type(x) is int and 3<=x<=HORIZON for x in series),'confirmation series')
    start = t['touch_first']
    need(start is None or type(start) is int and 1<=start<=HORIZON,'invalid onset')
    need(t['grasp_first']==(grips[0] if grips else None) and
         (not grips or start is not None and start+2<=grips[0]),'grip chronology')
    need(type(t['other_run3']) is bool and uint(t['other_steps'],HORIZON) and
         t['other_total3'] is (t['other_steps']>=3) and (not t['other_run3'] or t['other_total3']),
         'invalid bystander run')
    contact = t['terminal_contact_steps']
    need(all(uint(n,10) and n>0 for n in contact.values()) and set(t['terminal_disallowed'])<=set(contact)
         and type(t['goal_maintained']) is bool and t['strict'] is (t['goal_maintained'] and not contact)
         and t['relaxed'] is (t['goal_maintained'] and not t['terminal_disallowed']) and
         proc['targets_released'] is (target not in contact),'invalid release or terminal')
    count = side['contact_ticks']
    bodies = list(side['by_body'].values())
    need(bodies and target not in side['by_body'] and uint(count,HORIZON) and t['other_steps']<=count and
         all(uint(v['contact_ticks'],count) and finite(v['max_mm']) and finite(v['max_deg']) and
             v['within_limits'] is (v['max_mm']<=10+1e-9 and v['max_deg']<=10+1e-9) for v in bodies)
         and count<=sum(v['contact_ticks'] for v in bodies),'invalid contact union or body limits')
    moved = any(not v['within_limits'] for v in bodies)
    minimal = count<=2 and not moved
    tolerant = t['goal_maintained'] and target not in contact and minimal
    first = tolerant and t['strict'] and not count and len(grips)==len(close)==1
    need(side['minimal_effect'] is minimal and quality['tolerant'] is tolerant and quality['first_pass'] is first
         and proc['regrasp'] is (len(grips)>1) and proc['extra_close'] is (len(close)>1)
         and quality['with_regrasp'] is (tolerant and len(grips)>1)
         and quality['with_light_contact'] is (tolerant and count>0),'contradictory process quality')
    flags = dict(touched=start is not None,grasped=bool(grips),regrasp=len(grips)>1,
                 ever_strict=status!='never',strict=t['strict'],relaxed=t['relaxed'],tolerant=tolerant,
                 first_pass=first,with_regrasp=quality['with_regrasp'],with_light_contact=quality['with_light_contact'],
                 other_run3=t['other_run3'],bystander_moved=moved,nonminimal_effect=not minimal)
    return flags,hold


def fraction(n,d):
    return dict(yes=n,n=d,rate=n/d if d else None)


def histogram(ticks):
    return dict(Counter('none' if x is None else str(x) for x in ticks))


def describe(rows):
    flags,holds = zip(*rows,strict=True)
    followed = follow.summarize(holds,HORIZON)
    c = followed['categories']
    return dict(n=len(rows),counts={k:sum(v[k] for v in flags) for k in flags[0]},opportunities=c,
                lost_by_end=fraction(sum(u['endpoint_strict_loss'] is True for u in holds),len(rows)-c['never']),
                passed_given_observed=fraction(c['passed'],c['passed']+c['failed']),
                lost_after_pass=fraction(followed['lost_at_end_after_pass'],c['passed']))


def compare(reference, altered):
    fields = reference[0][0]
    both = [(a['strict20'],b['strict20']) for (_,a),(_,b) in zip(reference,altered,strict=True)
            if a['followed'] and b['followed']]
    paired = {k:follow.paired([(a[0][k],b[0][k]) for a,b in zip(reference,altered,strict=True)]) for k in fields}
    return dict(paired=paired,common_followed=len(both),strict20=follow.paired(both) if both else None)


def errors(records):
    wires = [r['wire'] for r in records]
    changes = [r['change'] for r in records]
    cells = len(records)*(HORIZON-CUT)*6
    squared = math.fsum(w['squared'] for w in wires)
    return dict(values=cells,ticks=cells//6,rms=math.sqrt(squared/cells),peak=max(w['max_abs'] for w in wires),
                changed_values=sum(w['changed_values'] for w in wires),changed_ticks=sum(w['changed_ticks'] for w in wires),
                signed_zero=sum(w['signed_zero'] for w in wires),first_numeric=histogram(w['first'] for w in wires),
                first_wire=histogram(w['first_wire'] for w in wires),first_state=histogram(x['first_state'] for x in changes),
                different_states=sum(x['different_states'] for x in changes),different_ends=sum(x['different_end'] for x in changes))


def panel(groups):
    """One confirmed common-source triple per row. Call only after verifying the complete, pinned assignment."""
    need(groups and all(set(g)=={'f32',*SCALES} for g in groups),'incomplete triples')
    by_mode = {}
    for mode in ('f32',*SCALES):
        for g in groups:
            channel(mode,g[mode]['wire'],g[mode]['change'])
        by_mode[mode] = [events(g[mode]['physical']['process']) for g in groups]
    return dict(by_mode={m:describe(rows) for m,rows in by_mode.items()},
                vs_original={m:dict(**compare(by_mode['f32'],by_mode[m]),wire=errors([g[m] for g in groups]))
                             for m in SCALES})
