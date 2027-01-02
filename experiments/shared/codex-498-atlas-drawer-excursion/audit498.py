"""Independent set/window recount. No simulation, controller or original grading code."""
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
PLAN = '26ef8145f6dcd900d1e496303c5cd4f28bdd6c0be0fde355d3735bb7968b43bc'


def pin(x):
    raw = json.dumps(x,sort_keys=True,allow_nan=False,separators=(',',':')).encode('ascii')
    return hashlib.sha256(raw).hexdigest()


def require(test):
    if not test:
        raise ValueError('drawer audit failed')


def judge(initial,goal,rows):
    require(len(rows)==280)
    displacements = [r[0]-initial[0] for r in rows]
    hits = {t for t,x in enumerate(displacements,1) if goal-12000 <= x <= goal+12000}
    clear = {t for t,(x,r) in enumerate(zip(displacements,rows),1) if abs(x)<=12000 and r[5]==0}
    windows = {t:set(range(t-19,t+1)) for t in range(20,281)}
    first = min((t for t,inside in windows.items() if inside<=hits),default=None)
    restored = [t for t,inside in windows.items() if first and t>first and inside<=clear]
    end = min(restored,default=None)
    sides = [t for t,r in enumerate(rows) if r[5] & 30]
    ds = [0]+displacements
    moves = {t:ds[t]-ds[t-1] for t,r in enumerate(rows,1) if r[5]%2==1}
    inward = sum(v for t,v in moves.items() if not first or t<=first)
    outward = inward-sum(moves.values())
    touch = inward>=goal-12000 and outward>=goal-12000
    safe = all(s<=5000 and a<=5000 and abs(m-initial[1])<=5000 and abs(b-initial[2])<=5000 and support and other
               for top,m,b,s,a,flags,support,other in rows)
    peak = max(ds)
    match = goal-12000<=peak<=goal+12000
    terminal = windows[280]<=clear
    longest = max([0]+[next((d for d in range(281) if t+d not in hits),280) for t in hits if t-1 not in hits])
    success = bool(end and terminal and match and touch and safe)
    return dict(strict=success and not sides,low_impact=success and len(sides)<=2,
                first_hit=min(hits,default=None),first_dwell=first,longest_dwell=longest,first_restore20=end,
                restore_lost=bool(end and set(range(end,281))-clear),peak_um=peak,peak_ok=match,
                final_error_um=ds[-1],contact_in_um=inward,contact_out_um=outward,contact_both=touch,
                returned20=terminal,other_ticks=len(sides),movement_safe=safe,
                native_guard20=all(row[-1] for row in rows[260:]))


def audit(phase):
    p = json.loads((ROOT/'plan.json').read_bytes())
    require(pin(p)==PLAN and phase in ('dev','transfer'))
    token = json.loads((ROOT/(phase+'.release.json')).read_bytes())
    doc = json.loads(gzip.decompress((ROOT/(phase+'.json.gz')).read_bytes()))
    seal = json.loads((ROOT/(phase+'.seal.json')).read_bytes())
    require(pin(doc)==seal['evidence'] and pin(token)==doc['release'] and token['plan']==PLAN and
            p['phases'][phase]==token['groups'] and token['phase']==phase)
    groups = []
    for i,units in zip(token['groups'],doc['groups'],strict=True):
        spec = p['groups'][i]
        screen = units[0]['screen']
        require(len(units)==3 and len({u['motion']['commands'] for u in units})==3)
        excluded = [] if screen['pixels'][0]>=64 and screen['pixels'][1]>=32 else ['visibility']
        rows = []
        for j,(u,arm) in enumerate(zip(units,['four','eight','idle'])):
            m = u['motion']
            require(screen==u['screen'] and m['start']==pin(screen['start']) and u['replayed']==pin(m) and
                    m['key']==spec['keys'][j] and m['bddl']==spec['bddl'][j==1] and m['sim_us']==14_000_000)
            grades = [judge(screen['start']['q_um'],goal,m['signals']) for goal in (40000,80000)]
            if {k for k,g in enumerate(grades) if g['strict']}!=({j} if j<2 else set()) or (j==2 and any(g['low_impact'] for g in grades)):
                excluded.append(arm)
            rows.append(dict(arm=arm,grades=grades))
        groups.append(dict(index=i,screen=screen,eligible=not excluded,excluded=excluded,rows=rows))
    n = len(groups)
    report = dict(phase=phase,groups=groups,attempts=3*n,replays=3*n,ticks=840*n,
                  policy_score=None,eligible=sum(x['eligible'] for x in groups))
    require(pin(report)==seal['report'])
    print(phase,report['eligible'],n,pin(report))
    return groups


if __name__=='__main__':
    for group in audit(sys.argv[1]):
        for j,v in enumerate(group['rows']):
            g = v['grades'][int(j==1)]
            print(group['index'],v['arm'],g['peak_um'],g['longest_dwell'],g['final_error_um'],g['other_ticks'],
                  g['returned20'],[x['strict'] for x in v['grades']])
