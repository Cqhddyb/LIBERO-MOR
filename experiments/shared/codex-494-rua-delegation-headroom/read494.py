"""Does the delegated prefix change which (if either) continuation can still pass?"""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import dispatch494 as act
from dispatch494 import tx, task, base, digest, canonical, need, HERE, MODES

PLAN = '2a91c383a94db62514ad0e0fee0d31e4040eeccdb3272ee744a781a403c17e13'
SEAL = '27d0e2ef92f98a8d592a8aae8c5a6f6b4fbd9a254c80a655edb1b65e143130aa'
ORDER = ('native',*MODES)
GRADES = ('strict','tolerant','nominal20')
STATES = ('neither','continue_only','patch_only','both')


def point(pair,role,line):
    outputs = []
    for u in pair:
        tr = u['motion']['signals']
        a = task.score(tr,role,line)
        need(canonical(a)==canonical(base.second.judge(tr,role,line)), 'disagreeing path judges')
        outputs.append({k:a[k] for k in (*GRADES,'longest_dwell','forward_um','high_loss_ticks','outside_ticks')})
    progress = base.card.progress(pair[0]['motion']['signals'],role,line)
    return dict(object_at_handoff=progress,branches=outputs)


def panel():
    spec,groups,_ = act.design()
    table = base.parent.ref.read(HERE/'evidence.json.gz')
    need(digest(spec)==PLAN==table['plan'] and digest(table)==SEAL and len(table['units'])==192,
         'incomplete or changed evidence')
    _,_,reference = tx.live.clock.reg.old.original()
    rows = []
    for n in range(32):
        i,j,lost = tx.live.clock.POINTS[n]
        line = groups[i]['screens'][0]['start']['line_um']
        previous = reference['units'][n*2:n*2+2]
        row = dict(index=i,role=j,lost=lost,native=point(previous,j,line))
        for k,name in enumerate(MODES):
            pos = n*6+2*k
            jobs = spec['jobs'][pos:pos+2]
            current = table['units'][pos:pos+2]
            for b,(job,u,v) in enumerate(zip(jobs,current,previous,strict=True)):
                need((job['index'],job['role'],job['lost'])==(i,j,lost) and job['patch'] is bool(b) and
                     job['proof']['mode']==name and u['receipt']['reference']==v['motion']['commands'] and
                     u['motion']['signals'][:125]==v['motion']['signals'][:125], 'incorrect counterfactual match')
                act.check(job,u,groups)
            act.pair(*current)
            row[name] = point(current,j,line)
        rows.append(row)
    return rows


def state(bits):
    need(len(bits)==2 and all(type(v) is bool for v in bits),'two observed Boolean grades required')
    return STATES[int(bits[0])+2*int(bits[1])]


def compare(original,observed):
    """Fix the native best action (continue on ties) and measure avoidable vs unavoidable losses."""
    need(len(original)==len(observed)>0 and len(original)%2==0,'missing paired interruption')
    matrix = {x:{y:0 for y in STATES} for x in STATES}
    fixed = []
    possible = []
    for a,b in zip(original,observed,strict=True):
        matrix[state(a)][state(b)] += 1
        fixed.append(b[int(a[1] and not a[0])])
        possible.append(any(b))
    def both(v):
        return sum(a and b for a,b in zip(v[::2],v[1::2],strict=True))
    def paired(bits):
        return dict(passed=sum(bits),passed_both_doses=both(bits),by_loss=[sum(bits[k::2]) for k in (0,1)])
    old = list(map(any,original))
    lost = sum(pre and not now for pre,now in zip(old,fixed,strict=True))
    impossible = sum(pre and not now for pre,now in zip(old,possible,strict=True))
    changed = sum(x!=y for x,y in zip(map(state,original),map(state,observed),strict=True))
    benefit = sum(pre and not chosen and any_new for pre,chosen,any_new in zip(old,fixed,possible,strict=True))
    need(lost==impossible+benefit,'unaccounted change')
    return dict(n=len(original),matrix=matrix,support_changed=changed,support_kept=len(old)-changed,
                opposite_only=matrix['patch_only']['continue_only']+matrix['continue_only']['patch_only'],
                continue_only_strategy=paired([q[0] for q in observed]),always_patch=paired([q[1] for q in observed]),
                original_best_fixed=paired(fixed),achievable=paired(possible),lost_using_old_choice=lost,
                lost_but_recoverable=benefit,became_impossible=impossible,
                newly_possible=sum(not a and b for a,b in zip(old,possible,strict=True)))


def ranges(rows,name):
    def series(x,y):
        delta = [a-b for a,b in zip(x,y,strict=True)]
        return dict(span=[min(x),max(x)],paired_span=[min(delta),max(delta)],n_changed=sum(d!=0 for d in delta))
    result = dict(object_progress_um=series([r[name]['object_at_handoff']['um'] for r in rows],[r['native']['object_at_handoff']['um'] for r in rows]),
                  threshold_flips=sum(r[name]['object_at_handoff']['reached']!=r['native']['object_at_handoff']['reached'] for r in rows))
    for b,k in enumerate(('continue','patch')):
        new = [r[name]['branches'][b] for r in rows]
        old = [r['native']['branches'][b] for r in rows]
        result[k] = {f:series([x[f] for x in new],[y[f] for y in old]) for f in ('forward_um','longest_dwell')}
        result[k].update(outside=sum(x['outside_ticks']>0 for x in new),high_loss=sum(x['high_loss_ticks']>0 for x in new),
                         held20=sum(x['longest_dwell']>=20 for x in new))
    return result


def example():
    from audit494 import verify
    rows = panel()
    results = {}
    for name in ORDER:
        report = dict(path=ranges(rows,name),doses={})
        for grade in GRADES:
            def bits(k):
                return [(r[k]['branches'][0][grade],r[k]['branches'][1][grade]) for r in rows]
            a,b = bits('native'),bits(name)
            result = compare(a,b)
            verify(a,b,result)
            report[grade] = result
        for lost in (2,9):
            report['doses'][str(lost)] = ranges([r for r in rows if r['lost']==lost],name)
        results[name] = report
    return dict(panel='delegation-headroom',plan=PLAN,evidence=SEAL,sites=32,requests=16,starts=4,
                note='Physical support only; no new model choices or real-time score.',modes=results,rows=rows)


def text_card(doc):
    lines = [doc['note'],'mode | continue | patch | either | changed pair | fixed-choice losses | recoverable | impossible']
    for k in ORDER:
        s = doc['modes'][k]['strict']
        counts = [s[f]['passed'] for f in ('continue_only_strategy','always_patch','achievable')]
        counts += [s[f] for f in ('support_changed','lost_using_old_choice','lost_but_recoverable','became_impossible')]
        lines.append(k+' | '+' | '.join(map(str,counts)))
    lines.append('Denominator: 32 sites, 16 paired instructions, four starts. Strict grades.')
    return '\n'.join(lines)


if __name__=='__main__':
    card = example()
    print(text_card(card))
    print(digest(card))
