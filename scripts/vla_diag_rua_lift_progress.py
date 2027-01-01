"""Read-only milestones for the verified 438 lift protocol. No new success definition."""
from collections import Counter

import vla_diag_rua_lift as host
from vla_diag_rua_lift import digest, need

VERSION = 'lift-conditional-progress-1'
STEPS = ('grip', 'hold', 'lower', 'home_window', 'final_window', 'tolerant', 'strict')
FLAGS = ('no_target_grip', 'other_grip_only', 'high_unheld', 'regrasp', 'lost_after_done',
         'safety_violation', 'tolerant_only')


def milestones(grade, other):
    """Identify missing prerequisites, not a time or cause of failure. One-based end ticks."""
    ticks = {name:grade[key] for name,key in [('hold','first_hold'),('lower','first_lowered'),
                                            ('home_window','first_done')]}
    ticks['grip'] = grade['grips'][0]['start'] + 2 if grade['grips'] else None
    reached = {k:ticks[k] is not None for k in STEPS[:4]}
    reached.update(final_window=grade['final20'], tolerant=grade['tolerant'], strict=grade['strict'])
    need(all(type(v) is bool for v in reached.values()) and
         all(not reached[b] or reached[a] for a,b in zip(STEPS,STEPS[1:])), 'non-nested lift milestones')
    observed = [ticks[k] for k in STEPS[:4] if reached[k]]
    need(all(type(t) is int and 1<=t<=280 for t in observed) and all(a<b for a,b in zip(observed,observed[1:])),
         'invalid milestone times')
    need(grade['lost_after_done']==(reached['home_window'] and not reached['final_window']), 'lost-window mismatch')
    flags = dict(no_target_grip=not reached['grip'], other_grip_only=bool(other['grips']) and not reached['grip'],
                 high_unheld=grade['high_loss_ticks']>0, regrasp=grade['regrasp'],
                 lost_after_done=grade['lost_after_done'], safety_violation=not grade['safe'],
                 tolerant_only=reached['tolerant'] and not reached['strict'])
    return dict(first_missing=next((k for k in STEPS if not reached[k]), 'passed'),
                nominal=grade['nominal20'], reached=reached, first_confirmation=ticks, flags=flags)


def ratio(hits, total):
    need(type(hits) is int and type(total) is int and 0<=hits<=total, 'invalid conditional denominator')
    return dict(count=hits, eligible=total, rate=hits/total if total else None)


def summarize(rows):
    """Groups must be complete, distinct quartets. Never pool treatment arms here."""
    n = len(rows)
    groups = Counter(x['quartet'] for x in rows)
    need(n>0 and len(groups)*4==n and all(v==4 for v in groups.values()) and
         all(type(x['role']) is int and 0<=x['role']<4 for x in rows) and
         len({(x['quartet'],x['role']) for x in rows})==n, 'partial or duplicate quartet')
    waterfall, presented = {}, n
    for step in STEPS:
        passed = sum(x['reached'][step] for x in rows)
        waterfall[step] = ratio(passed, presented)
        need(presented-passed==sum(x['first_missing']==step for x in rows), 'misattributed stop')
        presented = passed
    need(presented==sum(x['first_missing']=='passed' for x in rows), 'unaccounted outcome')
    nominal = [x for x in rows if x['nominal']]
    def failures(items):
        return {name:sum(x['first_missing']==name for x in items) for name in (*STEPS,'passed')}
    def flags(items):
        return {k:sum(x['flags'][k] for x in items) for k in FLAGS}
    cross = {}
    for key in ('strict','tolerant'):
        same = sum(x['reached'][key] for x in nominal)
        only = waterfall[key]['count']-same
        cross[key] = dict(both=same, nominal_only=len(nominal)-same, process_only=only,
                          neither=n-len(nominal)-only, verified_given_nominal=ratio(same,len(nominal)))
    return dict(requests=n, quartets=len(groups), conditional=waterfall, first_missing=failures(rows),
                flags=flags(rows), nominal=dict(count=len(nominal), first_missing=failures(nominal),
                                                flags=flags(nominal), cross=cross))


def from_verified(result, evidence):
    """Internal projection of host.verify's return value. Do not accept participant-supplied scores."""
    need(result['protocol']==host.VERSION and result['pin']==evidence['plan'] and
         result['seal']==digest(evidence), 'misbound progress data')
    rows = []
    for r,u in zip(result['rows'],evidence['units'],strict=True):
        role = r['role']
        signals = u['record']['signals']
        grade = host.judge(signals,role)
        need(grade==r['grade'], 'different physical grade')
        # Other means the other candidate, not the passive third object. Same height code.
        rows.append(dict(quartet=r['quartet'],role=role,**milestones(grade,host.judge(signals,role ^ 2))))
    outcomes = summarize(rows)
    counts = result['card']['episodes']
    need(outcomes['requests']==result['card']['requests']==result['transport']['replays'] and
         all(outcomes['conditional'][k]['count']==counts[k] for k in ('strict','tolerant')) and
         outcomes['nominal']['count']==counts['nominal20'] and
         outcomes['nominal']['cross']['strict']['nominal_only']==counts['nominal_but_not_strict'], 'count drift')
    return dict(version=VERSION, source_report=digest(result), pin=result['pin'], seal=result['seal'],
                summary=outcomes, rows=rows)


def text(card):
    s = card['summary']
    nom = s['nominal']
    def display(k,v):
        return k+': '+(f"{v['count']}/{v['eligible']}" if v['eligible'] else 'n/a')
    return ['Reached / previous stage: '+'   '.join(display(k,s['conditional'][k]) for k in STEPS),
            f"Nominal last window: {nom['count']}/{s['requests']}   Of these without target grip: "
            f"{nom['flags']['no_target_grip']}   Of these lost after completion: {nom['flags']['lost_after_done']}",
            'First missing prerequisite: '+', '.join(f'{k}={v}' for k,v in s['first_missing'].items() if v)]
