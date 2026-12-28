"""Standard-library audit from the original files. No imports from the evaluator or paired sweep."""
from pathlib import Path
import gzip
import hashlib
import json
import sys

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent/'codex-188-rua-live-learned-handoff'
PIN = '0f4039d763f411fc01199c4536ff2b5396683e8e6682d2cf651ef131a7342250'
REGISTRATION = '0907e5c35d214b37d1490aec1dceae162df7396775e2b5782ded007220fe56bf'
PILOT = '489a759826571c4446de15b9f007cfe5d92f31ed7ac5ec9fc94ee720078ca8ea'


def verify(ok):
    if not ok:
        raise ValueError('unverified source, transport or time summary')


def read(path):
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix=='.gz' else raw)


def sha(x):
    return hashlib.sha256(json.dumps(x,allow_nan=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def middle(x):
    a = sorted(x)
    return a[len(a)//2] if len(a)%2 else (a[len(a)//2-1]+a[len(a)//2])/2


def recount(rows):
    if not rows:
        return None
    times = [(r['DD'],r['SD']) for r in rows]
    # Only the comparisons at an observed finish time + 1 can change.
    boundaries = sorted({t+1 for pair in times for t in pair})
    spans = [(sum((x<start)!=(y<start) for x,y in times),start,stop-1)
             for start,stop in zip(boundaries,boundaries[1:])]
    best = max((n for n,_,_ in spans),default=0)
    ranges = []
    for n,a,b in spans:
        if n==best and n:
            if not ranges or a!=ranges[-1][1]+1:
                ranges.append([a,b])
            else:
                ranges[-1][-1] = b
    fixed = {}
    for t in [14,28,120]:
        d = t*10**9
        fixed[str(d)] = dict(both=sum(max(x,y)<d for x,y in times),neither=sum(min(x,y)>=d for x,y in times),
                             direct_only=sum(x<d<=y for x,y in times),delegated_only=sum(y<d<=x for x,y in times))
    return dict(n=len(rows),matched_queries=sum(r['queries'] for r in rows),returned=sum(r['returned'] for r in rows),
                sd_faster=sum(y<x for x,y in times),dd_faster=sum(x<y for x,y in times),tied=sum(x==y for x,y in times),
                median_sd_minus_dd_ns=middle(y-x for x,y in times),median_absolute_gap_ns=middle(abs(x-y) for x,y in times),
                max_disagreement=dict(pairs=best,inclusive_ns=ranges),observed_by_deadline=fixed)


def check(mode):
    verify(mode in ('pilot','full'))
    design = read(HERE/'plan.json')
    src = read(SOURCE/'screened.json')
    parent = read(SOURCE/'plan.json')
    verify(sha(src)==PIN and sha(design)==REGISTRATION and sha(parent)==src['roster']==design['source'])
    verify(src['omitted_groups']==[4,16] and src['quarantined']==[18,64])
    verify(sha(read(HERE/'pilot.json'))==PILOT)
    pilot = mode=='pilot'
    card = read(HERE/('pilot.json' if pilot else 'card.json'))
    slots = {}
    for k in range(-1,0 if pilot else 8):
        f = 'pilot.json' if k<0 else ('interrupted' if k in (3,7) else 'shard')+str(k)+'.json.gz'
        batch = read(SOURCE/f)
        verify(sha(batch)==src['bindings'][str(k)])
        for rec in batch:
            slot = rec['ticket']['slot']
            verify(slot not in slots and rec['ticket']['roster']==src['roster'] and
                   rec['ticket']['key']==parent['jobs'][slot]['key'] and
                   rec['exclusive_at_end'] is (slot not in (18,64)))
            slots[slot] = rec
    verify(sorted(slots)==list(range(4 if pilot else 128)))
    groups = [0] if pilot else [g for g in range(32) if g not in (4,16)]
    verify(card['groups']==groups and card['mode']==mode and card['source']==PIN and card['roster']==REGISTRATION
           and card['new_physical']==card['new_calls']==0 and set(card['by_cut'])=={'140','145'})
    for cut in (140,145):
        observed = []
        for g in groups:
            selected = [i for i in range(4*g,4*g+4) if parent['jobs'][i]['cut']==cut]
            a,b = (slots[i] for i in selected)
            x,y = a['wire'],b['wire']
            verify({x['path'],y['path']}=={'DD','SD'} and a['prefix']==b['prefix'] and
                   a['replay']==b['replay']==sha(a['physical'])==sha(b['physical']) and
                   x['commands']==y['commands']==a['physical']['commands_sha256'])
            job = parent['jobs'][selected[0]]
            fields = {k:v for k,v in job.items() if k not in ('key','path')}
            cond = sha([src['roster'],fields])
            for i,w in zip(selected,(x,y),strict=True):
                j = parent['jobs'][i]
                verify(j['path']==w['path'] and all(j[k]==v for k,v in fields.items()) and
                       w['cut']==cut and w['acknowledged']==w['ticks']==280 and w['chunk']==10 and
                       0<w['elapsed_ns']<j['wall_ns']==120_000_000_000)
                count = (cut+9)//10 if w['path']=='SD' else 0
                verify(w['returned']==w['actionable']==count)
                frames = list(range(0,cut,10))+list(range(cut,280,10))
                for q,t,t2 in zip(w['queries'],frames,frames[1:]+[280],strict=True):
                    verify(q['frame']==t and q['count']==t2-t and
                           q['writer']==('skill' if w['path']=='SD' and t<cut else 'direct'))
            for u,v in zip(x['queries'],y['queries'],strict=True):
                verify(all(u[k]==v[k] for k in ('packet','output','sent')))
            lo,hi = sorted((x['elapsed_ns'],y['elapsed_ns']))
            observed.append(dict(condition=cond,first=x['path'],queries=len(x['queries']),returned=(cut+9)//10,
                                 one_side_ns=None if lo==hi else [lo+1,hi],**{w['path']:w['elapsed_ns'] for w in (x,y)}))
        report = card['by_cut'][str(cut)]
        verify(report['plan']==design[mode][str(cut)] and report['cut']==cut and report['rows']==observed and
               report['all']==recount(observed) and report['by_first']=={
                   name:recount([r for r in observed if r['first']==name]) for name in ('DD','SD')})
    return sha(card)


if __name__=='__main__':
    print(check(sys.argv[1]))
