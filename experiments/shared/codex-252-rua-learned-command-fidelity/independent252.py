"""Independent recount of public transport evidence. Python standard library only."""
from collections import Counter
import math

MODES = ('f32','q127','q7')


def check(ok, label):
    if not ok:
        raise ValueError(label)


def rebuild(raw):
    proc = raw['physical']['process']
    t = proc['terminal']
    (target,grabs), = proc['stable_grips'].items()
    contact = t['terminal_contact_steps']
    side = proc['collateral']
    collision = side['contact_ticks']
    displaced = any(max(b['max_mm'],b['max_deg']) > 10+1.e-9 for b in side['by_body'].values())
    risk = displaced or collision>=3
    clean = t['goal_maintained'] and not contact
    loose = t['goal_maintained'] and not t['terminal_disallowed']
    weak = t['goal_maintained'] and target not in contact and not risk
    first = weak and clean and collision==0 and len(grabs)==1 and len(proc['close_segments'])==1
    check(proc['protocol']=='atlas-process-v1' and clean is t['strict'] and loose is t['relaxed'] and
          (not risk) is side['minimal_effect'] and weak is proc['quality']['tolerant'] and
          first is proc['quality']['first_pass'] and bool(grabs)==(t['grasp_first'] is not None), 'event disagreement')
    reached = t['strict_first']
    check(t['horizon']==280 and (reached is None or type(reached) is int and 10<=reached<=280), 'invalid onset')
    eligible = reached is not None and reached<=260
    check(t['followed'] is eligible and (type(t['strict20']) is bool if eligible else t['strict20'] is None)
          and (not clean or reached is not None), 'hold requires a full opportunity')
    gap = t['any_later_strict_loss']
    if reached is None:
        check(gap is None, 'loss without an onset')
    else:
        check(type(gap) is bool and (clean or gap) and (t['strict20'] is not False or gap), 'missing loss')
        # After a passed hold a loss needs another tick; restoring strict then needs ten clean ticks.
        if gap:
            check(reached+20*int(t['strict20'] is True)+1+10*int(clean)<=280, 'loss outside the horizon')
    status = ('passed' if t['strict20'] else 'failed') if eligible else ('never' if reached is None else 'late')
    check(t['endpoint_strict_loss'] is (None if reached is None else not clean), 'end loss mismatch')
    return dict(strict=clean,relaxed=loose,tolerant=weak,first_pass=first,touched=t['touch_first'] is not None,
                grasped=bool(grabs),regrasp=len(grabs)>1,ever_strict=reached is not None,
                other_run3=t['other_run3'],bystander_moved=displaced,nonminimal_effect=risk,
                with_regrasp=weak and len(grabs)>1,with_light_contact=weak and collision>0), status


def conditional(n,d):
    return {'n':d,'yes':n,'rate':None if d==0 else n/d}


def totals(events):
    outcomes = Counter({s:0 for s in ('never','late','failed','passed')})
    counts = Counter()
    lost = lost_after_hold = 0
    for flags,s in events:
        outcomes[s] += 1
        counts.update({k:int(v) for k,v in flags.items()})
        if not flags['strict']:
            lost += int(s!='never')
            lost_after_hold += int(s=='passed')
    passed = outcomes['passed']
    return dict(n=len(events),counts=dict(counts),opportunities=dict(outcomes),
                lost_by_end=conditional(lost,counts['ever_strict']),
                lost_after_pass=conditional(lost_after_hold,passed),
                passed_given_observed=conditional(passed,passed+outcomes['failed']))


def paired(pairs):
    bins = [0]*4
    for a,b in pairs:
        bins[2*int(a)+int(b)] += 1
    return dict(n=sum(bins),neither=bins[0],right_only=bins[1],left_only=bins[2],both=bins[3])


def residual(records):
    n = len(records)*160
    sq = []
    result = dict(ticks=n,values=n*6,peak=0.,changed_ticks=0,changed_values=0,signed_zero=0,
                  different_ends=0,different_states=0)
    times = {k:Counter() for k in ('first_numeric','first_wire','first_state')}
    for row in records:
        w,c = row['wire'],row['change']
        for k in ('changed_ticks','changed_values','signed_zero'):
            result[k] += w[k]
        result['different_ends'] += int(c['different_end'])
        result['different_states'] += c['different_states']
        result['peak'] = max(w['max_abs'],result['peak'])
        sq.append(w['squared'])
        for k,v in zip(times,(w['first'],w['first_wire'],c['first_state']),strict=True):
            check(v is None or type(v) is int and v in range(121,281), 'changed prefix')
            times[k]['none' if v is None else str(v)] += 1
        check(c['first_state'] is None or w['first'] is not None and w['first']<=c['first_state'], 'state precedes signal')
    result['rms'] = math.sqrt(math.fsum(sq)/result['values'])
    return dict(result,**{k:dict(v) for k,v in times.items()})


def recount(triples):
    check(triples and all(set(row)==set(MODES) for row in triples), 'incomplete alternatives')
    classified = {m:[rebuild(row[m]) for row in triples] for m in MODES}
    head = {m:totals(events) for m,events in classified.items()}
    vs = {}
    for m in MODES[1:]:
        joined = list(zip(classified['f32'],classified[m],strict=True))
        shared = [(s=='passed',t=='passed') for (_,s),(_,t) in joined
                  if s in ('passed','failed') and t in ('passed','failed')]
        changes = {k:paired((a[k],b[k]) for (a,_),(b,_) in joined) for k in head[m]['counts']}
        vs[m] = dict(paired=changes,common_followed=len(shared),strict20=paired(shared) if shared else None,
                     wire=residual([row[m] for row in triples]))
    return dict(by_mode=head,vs_original=vs)
