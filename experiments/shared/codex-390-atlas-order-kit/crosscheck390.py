"""Independent process cross-check. Reads published channels, never imports either primary judge."""
import csv
import gzip
from itertools import accumulate
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SEQUENCES = HERE.parent/'codex-389-atlas-ordered-alignment'
DELIVERY = HERE.parent/'codex-391-rua-post-return-actuation'
REPORT = HERE.parent/'codex-392-rua-delivery-card/report'


def read(p):
    with gzip.open(p,'rt',encoding='ascii') as source:
        return json.load(source)


def check(ok):
    if not ok:
        raise ValueError('independent recount disagrees')


def first(flags):
    return next((k for k,flag in enumerate(flags,1) if flag), None)


def judge(samples, offsets, j):
    check(len(samples) == 560 and len(offsets) == 2 and all(len(x) == 16 for x in samples))
    robot, support = [list(col) for col in (zip(*samples))][12:15:2]
    free = [not r and s == 7 for r,s in zip(robot,support)]
    touches = sum(r >= 4 for r in robot)
    safe = all(sum(x*x for x in r[8:11]) <= 100000000 and max(r[3],r[7],r[11]) <= 10000
               and max(abs(r[2]),abs(r[6])) <= 5000 for r in samples)
    times, starts, stable, pushed, gaps = [], [], [], [], []
    for obj in (j,1-j):
        k, delta = 4*obj, offsets[obj]
        touch = [bool(m & (1 << obj)) for m in robot]
        starts.append(first(t or sum(x*x for x in r[k:k+3]) > 100000000 for r,t in zip(samples,touch)))
        x = [r[k] for r in samples]
        signed = [((b-a) if delta > 0 else (a-b)) if t else 0 for a,b,t in zip([0]+x,x,touch)]
        progress = list(accumulate(signed))
        pushed.append(progress[-1] >= 1000)
        gap = [abs(r[8]-r[k]+delta) for r in samples]
        gaps.append(gap)
        valid = [not t and bool(r[14] & (1<<obj)) and g <= 20000 and
                 max(abs(r[k]-delta),abs(r[k+1])) <= 20000 for t,r,g in zip(touch,samples,gap)]
        stable.append(valid)
        bad = list(accumulate((not (a and b) for a,b in zip(free,valid)), initial=0))
        times.append(next((n for n in range(20,561) if bad[n] == bad[n-20] and progress[n-1] >= 1000),None))
    early = starts[1] is not None and (times[0] is None or starts[1] <= times[0])
    lost = times[0] is not None and not all(stable[0][times[0]:])
    seq = not early and None not in times and starts[1] is not None
    released = all(all(v[-20:]) for v in [free,*stable])
    passing = safe and seq and not lost and all(pushed) and released
    return dict(first_ready=times[0], second_ready=times[1], second_start=starts[1], safe=safe, ordered=seq,
                premature=early, nominal20=all(r[15] == 3 for r in samples[-20:]), released20=released,
                relation20=all(max(g[-20:]) <= 20000 for g in gaps), lost_first=lost,
                strict=passing and not touches, low_impact=passing and touches <= 2)


def main():
    panels = [read(SEQUENCES/(p+'.json.gz')) for p in ('pilot','tail')]
    starts = {r['index']:r for panel in panels for r in panel['records']}
    check(set(starts) == set(range(32)))
    with (HERE/'qualification.csv').open(encoding='ascii',newline='') as f:
        candidates = list(csv.DictReader(f))
    check(len(candidates) == 64)
    def recount(r, j, i):
        gaps = starts[i]['screens'][0]['start']['gaps_um']
        return judge(r['motion']['signals'],gaps,j)
    active = controls = 0
    for i in range(32):
        arms = starts[i]['arms']
        controls += len(arms)
        for j in (0,1):
            values = candidates[2*i+j]
            check(int(values['index']) == i)
            if not arms:
                check(values['status'] == 'excluded' and not values['strict'])
                continue
            active += 1
            own = recount(arms[j],j,i)
            reverse = recount(arms[j],1-j,i)
            for k,v in dict(own,opposite_strict=reverse['strict']).items():
                check(values[k] == ('' if v is None else str(int(v))))
            for control in arms[2:]:
                check(not recount(control,j,i)['strict'])
    report = json.loads((REPORT/'card.json').read_bytes())
    rows = {x['key']:x for x in report['rows']}
    visited = set()
    for name in ('dev','confirm'):
        packet = read(DELIVERY/(name+'.json.gz'))
        for r in packet['records']:
            row = rows[r['key']]
            check(r['key'] not in visited)
            visited.add(r['key'])
            result = recount(r, row['first'], row['index'])
            check(all(row[k] == v for k,v in result.items()))
            if r['host']['fault'] is not None:
                obj = row['first'] if r['host']['fault'] == 140 else 1-row['first']
                delta = starts[row['index']]['screens'][0]['start']['gaps_um'][obj]
                check(report['absolute_gap_um'][r['key']] ==
                      [abs(delta+x[8]-x[4*obj]) for x in r['motion']['signals']])
    check(len(visited) == len(rows) == 20)
    print('verified',len(starts),'designs,',active,'opposite readings,',controls,'qualification controls,',
          len(visited),'Hybrid streams,',len(report['absolute_gap_um']),'traces')


if __name__ == '__main__':
    main()
