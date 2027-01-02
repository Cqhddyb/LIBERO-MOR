"""Score paired live/alternate continuations, not independent marginal success rates."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import physical492 as host
from plan492 import history, task, card, tool, base, design, digest, read, need, canonical, HERE, PHASES, verify_turn

PLAN = 'c073c15fc998e0b3a9afafdb94f11933563213c4799553dfd5db629ba01122d5'
GRADES = ('strict','tolerant','final20','nominal20')
CHOICES = ('continue','patch','eef','shadow','live')


def decode(record,screen,control,seen):
    """Only the live reply may select the trajectory that was written in the original world."""
    need(set(record) == {'live','shadow','live_path','counter_path'}, 'unexpected fields')
    live,other = record['live_path'],record['counter_path']
    host.paired(control,screen,live,other,record['live'])
    hand = live['hand']
    j = control['branches'][0]
    bits = {role:verify_turn(control,hand,role=='live',record[role],seen) for role in ('live','shadow')}
    need(live['patch'] is bits['live'], 'the actual actuator differs from the live reply')
    branches = sorted([live,other],key=lambda x:x['patch'])
    axis = screen['start']['line_um']
    marks = []
    for m in branches:
        trace = m['unit']['motion']['signals']
        first = task.score(trace,j['role'],axis)
        need(canonical(first) == canonical(base.second.judge(trace,j['role'],axis)), 'judges disagree')
        marks.append({k:first[k] for k in (*GRADES,'forward_um','outside_ticks','longest_dwell','high_loss_ticks')})
    target = card.progress(branches[0]['unit']['motion']['signals'],j['role'],axis)
    answers = {kind:record[kind]['value'] for kind in ('live','shadow')}
    wait = {kind:record[kind]['wait_ns'] for kind in answers}
    begin,end = live['interval']
    u = live['unit']
    return dict(index=j['index'],role=j['role'],lost=j['lost'],positive=control['positive'],
                target=target,hand_um=hand['um'],remaining=tool.remaining(end-begin),
                answer=answers,choices={'continue':False,'patch':True,'eef':hand['um']<tool.LIMIT,**bits},
                paths=marks, ns=dict(live_generation=record['live']['ns'],shadow_generation=record['shadow']['ns'],
                live_roundtrip=wait['live'],shadow_roundtrip=wait['shadow'],handback=end-begin,
                camera=u['camera_ns'],wall=u['wall_ns'],sim=u['motion']['sim_us']*1000))


def rows_for(phase,roster,groups,seen,seal,release):
    need(phase in PHASES and digest(roster) == PLAN, 'unregistered phase')
    grant = read(HERE/(phase+'.release.json'))
    doc = base.parent.ref.read(HERE/(phase+'.json.gz'))
    points = roster['points'][phase]
    need(digest(grant) == release and digest(doc) == seal and doc['plan'] == grant['plan'] == PLAN and
         doc['release'] == release and doc['phase'] == grant['phase'] == phase and
         grant['points'] == digest(points) and grant['calls'] == 2*len(points) and
         set(doc) == {'plan','phase','release','entries'}, 'wrong release or evidence')
    rows = []
    for c,entry in zip(points,doc['entries'],strict=True):
        screen = groups[c['branches'][0]['index']]['screens'][0]
        rows.append(decode(entry,screen,c,seen))
    return rows


def metrics(rows,choice):
    edits = [r['choices'][choice] for r in rows]
    answer = dict(patches=sum(edits),progress_correct=sum(v!=r['target']['reached'] for v,r in zip(edits,rows,strict=True)))
    for grade in GRADES:
        grades = [card.decision(r['paths'][0][grade],r['paths'][1][grade],e) for r,e in zip(rows,edits,strict=True)]
        counts = {k:sum(g[k] for g in grades) for k in grades[0]}
        counts.update(rescuable=counts['yes']-counts['both'],vulnerable=counts['no']-counts['both'],
                      baseline_failed=len(rows)-counts['no'],baseline_passed=counts['no'],
                      any_pass=counts['possible'],by_loss=[sum(v['chosen'] for v in grades[i::2]) for i in (0,1)],
                      requests_both=sum(a['chosen'] and b['chosen'] for a,b in zip(grades[::2],grades[1::2],strict=True)))
        need(counts['chosen']-counts['no'] == counts['rescue']-counts['harm'], 'broken gain decomposition')
        answer[grade] = counts
    return answer


def contrast(rows,a,b):
    changes = []
    for r in rows:
        x,y = r['choices'][a],r['choices'][b]
        changes.append((x!=y, int(r['paths'][int(y)]['strict'])-int(r['paths'][int(x)]['strict'])))
    return dict(changed=sum(c[0] for c in changes),better=sum(c[1]==1 for c in changes),
                worse=sum(c[1]==-1 for c in changes),same=sum(c[1]==0 for c in changes))


def clock(rows):
    def describe(k):
        times = sorted(r['ns'][k] for r in rows)
        return dict(sum_ns=sum(times),median_rank_ns=times[(len(rows)-1)//2],p95_ns=times[(95*len(rows)-1)//100],
                    min_ns=times[0],max_ns=times[-1])
    fields = ('live_generation','live_roundtrip','handback','camera','wall','sim','shadow_generation','shadow_roundtrip')
    result = {name:describe(name) for name in fields}
    for x in rows:
        ns = x['ns']
        need(set(ns) == set(fields) and all(type(y) is int and y>0 for y in ns.values()) and
             ns['live_generation'] <= ns['live_roundtrip'] <= ns['handback'] < ns['wall'] < task.WALL_NS and
             ns['shadow_generation'] <= ns['shadow_roundtrip'] < task.WALL_NS and ns['camera'] < ns['wall'] and
             ns['sim'] == 14_000_000_000 and x['remaining'] == tool.remaining(ns['handback']), 'inconsistent timers')
    result.update(whole_run_within_sim=sum(r['ns']['wall'] <= r['ns']['sim'] for r in rows),
                  wall_minus_sim_ns=result['wall']['sum_ns']-result['sim']['sum_ns'],
                  roundtrip_writable=sum(tool.remaining(r['ns']['live_roundtrip'])>0 for r in rows),
                  handback_writable=sum(r['remaining']>0 for r in rows),
                  hypothetical_eligible_requests=sum(r['remaining']>0 and r['choices']['live'] for r in rows),
                  requested_after_expiry=sum(r['remaining']==0 and r['choices']['live'] for r in rows))
    return result


def summary(rows):
    need(len(rows) >= 2 and len(rows)%2==0, 'unpaired doses')
    subjects = set()
    for a,b in zip(rows[::2],rows[1::2],strict=True):
        sub = a['index'],a['role']
        need(sub == (b['index'],b['role']) and a['positive'] is b['positive'] and (a['lost'],b['lost']) == card.LOSSES
             and sub not in subjects, 'dose or wording mismatch')
        subjects.add(sub)
    modes = {name:metrics(rows,name) for name in CHOICES}
    for kind in ('live','shadow'):
        modes[kind].update(true=sum(r['answer'][kind] for r in rows),dose_changed=sum(
            x['choices'][kind]!=y['choices'][kind] for x,y in zip(rows[::2],rows[1::2],strict=True)))
    split = {}
    for field in ('index','positive','lost'):
        split[field] = {}
        for value in sorted({r[field] for r in rows}):
            subset = [r for r in rows if r[field] == value]
            hit = {k:sum(r['paths'][int(r['choices'][k])]['strict'] for r in subset) for k in CHOICES}
            split[field][str(value)] = dict(n=len(subset),strict=hit,actual_progress_um=[r['target']['um'] for r in subset],
                                          measured_hand_um=[r['hand_um'] for r in subset])
    return dict(n=len(rows),requests=len(subjects),modes=modes,selectors=dict(
                add_tool=contrast(rows,'shadow','live'),versus_rule=contrast(rows,'eef','live')),
                clocks=clock(rows),by=split,pace_success=None)


def text_card(report):
    a = report['summary']
    lines = ['Fixed carry skill | lockstep, one live Boolean choice. Shadow = matched offline control.',
             'mode: strict, tolerant, nominal, both doses, rescues / rescuable, harms / vulnerable']
    def f(k,n):
        return f'{k}/{n}' if n else 'n/a'
    for name in CHOICES:
        v = a['modes'][name]
        s = v['strict']
        items = [f(v[g]['chosen'],a['n']) for g in ('strict','tolerant','nominal20')]
        items += [f(s['requests_both'],a['requests']),f(s['rescue'],s['rescuable']),f(s['harm'],s['vulnerable'])]
        lines.append(name+': '+', '.join(items))
    delta = a['selectors']['add_tool']
    lines.append('Tool vs shadow: changed {changed}, better {better}, worse {worse}.'.format(**delta))
    c = a['clocks']
    lines.append('Live hand-back p50/p95 {:.3f}/{:.3f} s; budget left {}. Pace SR not measured.'.format(
        c['handback']['median_rank_ns']/1e9,c['handback']['p95_ns']/1e9,f(c['handback_writable'],a['n'])))
    return '\n'.join(lines)
