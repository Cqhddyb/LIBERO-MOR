"""Measure aligned post-switch windows on the existing matched lift/carry protocol. No dispatch."""
from collections import Counter
import vla_diag_rua_matched_delivery as match
import vla_diag_rua_load_window as reference
from vla_diag_pair_host import canonical, digest, need, read, save

WIDTH = reference.WIDTH


def tracking(signal, blocks, obj, t, h):
    """Observed following a real loaded boundary. The control side need not have switched."""
    exit_at = reason = None
    seen = 0
    status = 'still_loaded'
    for pos in range(t,t+WIDTH):
        if pos>=len(signal):
            reason='end_of_budget'
            break
        if blocks[pos//h]['writer']!='direct':
            reason='redelegated'
            break
        seen += 1
        x = signal[pos]
        if exit_at is not None or match.lift.load(x,obj):
            continue
        exit_at=pos+1
        if x[14] & (1<<obj):
            status='supported'
        elif x[4*obj+2]<=10000:
            status='near_table'
        else:
            status='high_loss'
    return dict(observed=seen,observed_outcome=status,censored=reason,first_exit_tick=exit_at,
                first_exit_offset=exit_at-t if exit_at is not None else None)


def shared_at(row,t):
    # Input at t is pre-action; the post-action blocks and signals must match only through t-1.
    diff = row['first_block_at']
    tick = row['first_signal_tick']
    return ((tick is None or tick>t) and (diff['packet'] is None or diff['packet']>t) and
            all(diff[k] is None or diff[k]>=t for k in ('applied','state','contacts')))


def align(row,units,h):
    signals = [u['record']['signals'] for u in units]
    blocks = [u['trace']['blocks'] for u in units]
    role = row['role']
    # Independent cross-check on actual switches only. Never relabel a Direct boundary as a hand-back.
    refs = [{e['last_skill_tick']:e for e in reference.events(s,role,b,h)}
            for s,b in zip(signals,blocks,strict=True)]
    events=[]
    for k in range(1,len(blocks[0])):
        owners = [match.switched(b,k) for b in blocks]
        if not any(owners):
            continue
        t=k*h
        before = [match.lift.load(x[t-1],role//2) for x in signals]
        direct = [b[k]['writer']=='direct' for b in blocks]
        prefix = shared_at(row,t)
        need(not prefix or before[0]==before[1], 'inconsistent matched load')
        why = ('not_both_direct' if not all(direct) else 'different_prefix' if not prefix else
               'empty' if not all(before) else 'matched_loaded')
        record = dict(at=t,switches=owners,both_direct=all(direct),same_prefix=prefix,loaded_before=before,
                      reason=why,changed_at_switch_block=None,windows=None)
        if why=='matched_loaded':
            windows = [tracking(s,b,role//2,t,h) for s,b in zip(signals,blocks,strict=True)]
            for switched,actual,lookup in zip(owners,windows,refs,strict=True):
                if switched:
                    need(lookup.get(t)==dict(actual,last_skill_tick=t),'switch window disagrees with event reader')
            record.update(changed_at_switch_block=blocks[0][k]['applied']!=blocks[1][k]['applied'],windows=windows)
        events.append(record)
    return dict(request=row['request'],group=row['group'],role=role,strict=row['strict'],events=events)


def count(events):
    eligible=[x for x in events if x['windows'] is not None]
    full=[x for x in eligible if all(w['censored'] is None for w in x['windows'])]
    partial=[x for x in eligible if any(w['censored'] is not None for w in x['windows'])]
    cells=Counter(tuple(w['observed_outcome']=='high_loss' for w in x['windows']) for x in full)
    return dict(boundaries=len(events),switches=[sum(e['switches'][j] for e in events) for j in (0,1)],
                reasons=dict(Counter(e['reason'] for e in events)),matched_loaded=len(eligible),complete=len(full),
                changed_first_block=sum(x['changed_at_switch_block'] for x in full),
                censored_pairs=len(partial),loss_seen_in_censored_pairs=sum(any(w['observed_outcome']=='high_loss'
                    for w in e['windows']) for e in partial),
                paired_high_loss=dict(both=cells[True,True],left_only=cells[True,False],right_only=cells[False,True],
                                      neither=cells[False,False]),
                profiles=[reference.summary([e['windows'][j] for e in full]) for j in (0,1)])


def compare(left,right):
    base = match.compare(left,right)
    h = left[0]['actor']['chunk']
    rows=[align(r,(a,b),h) for r,a,b in zip(base['rows'],left[2]['units'],right[2]['units'],strict=True)]
    all_events = count([e for r in rows for e in r['events']])
    first = [next((e for e in r['events'] if e['windows'] is not None),None) for r in rows]
    need(all_events['switches']==[s['switch_to_direct'] for s in base['transport']], 'switch tally mismatch')
    return dict(version='aligned-loaded-switch-v1',clock='lockstep',certified=False,delivery=digest(base),
                requests=len(rows),width_ticks=WIDTH,chunk=h,all_boundaries=all_events,
                first_matched_per_request=count([e for e in first if e is not None]),rows=rows)


def example():
    cases={}
    for number,left,right in [('439','direct','hybrid'),('441','keep','open')]:
        bank=match.archive(number)
        cases[f'{number}-{left}-{right}']=compare(bank[left],bank[right])
    folder=match.SCRIPTS.parent/'experiments/shared/codex-478-rua-crossed-carry'
    report=read(folder/'rest.summary.json')
    need(digest(report)=='73ea4d6bcf14912183a09f8237cb6b8cb41974148fe023aef9f972b0f8d39781','changed controls')
    for phase,seal in zip(('pilot','rest'),report['phases'],strict=True):
        reg=read(folder/(phase+'.release.json'))
        proof=read(folder/(phase+'.proof.json'))
        need(digest(proof)==seal and proof['release']==digest(reg),'changed carry phase')
        sides={k:(p,digest(p),match.carry.ref.ref.read(folder/f'{phase}.{k}.json.gz'),proof['seals'][k])
               for k,p in reg['plans'].items()}
        cases[f'478-{phase}-direct-hybrid']=compare(sides['direct'],sides['hybrid'])
    return cases


def line(name,doc):
    x=doc['all_boundaries']
    n=x['complete']
    loss=' vs '.join(f"{v['high_loss']}/{n} ({v['delayed']} delayed)" for v in x['profiles']) if n else 'n/a'
    return (f"{name}: {doc['requests']} requests, switches {x['switches']}; {x['matched_loaded']} matched loaded "
            f"boundaries, {x['censored_pairs']} censored pairs. High loss on first exit within {WIDTH} ticks: {loss}.")


def run(args):
    need((args.example and not args.left and not args.right) or (not args.example and args.left and args.right),
         'give --example or two complete sides')
    obj=example() if args.example else {'submission':compare(match.load(args.left),match.load(args.right))}
    need(args.expect is None or args.expect==digest(obj),'wrong aligned report')
    if args.out:save(args.out,obj)
    if args.text:
        print('Aligned lockstep windows; at least one path switched, both must now write Direct. Do not pool examples.')
        for name,r in obj.items():print(line(name,r))
        print('report',digest(obj))
    else:print(canonical(obj))
