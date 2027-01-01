"""Independent interval-based audit of 475. No original judge, model or simulation imports."""
import argparse
import gzip
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
PLAN = '91db9a9b0c4d41791e3de3941c77e1a51f8145f8c994dc177480b7540aa6cd5d'
IDLE = sha256(struct.pack('<7f', 0, 0, 0, 0, 0, 0, -1)*280).hexdigest()


def check(ok):
    if not ok:
        raise ValueError('carry evidence mismatch')


def encode(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('ascii')


def pin(x):
    return sha256(encode(x)).hexdigest()


def read(file):
    return json.loads((HERE/file).read_bytes())


def intervals(values):
    # One-based closed intervals of true observations.
    for active, seq in groupby(enumerate(values, 1), key=lambda item: item[1]):
        if active:
            ticks = [t for t, _ in seq]
            yield ticks[0], ticks[-1]


def judge(rows, j, line, vertical=False):
    check(len(rows) == 280 and all(len(r) == 18 and all(type(v) is int and abs(v) <= 10**7 for v in r)
                                    for r in rows))
    check(all(0 <= r[13] < 64 and 0 <= r[12] < 8 and 0 <= r[14] < 8 and 0 <= r[15] < 8 and r[16] in [0, 1]
              and all(0 <= r[k*4+3] <= 180000 and (not (r[13]//4**k % 4) or r[12]//2**k % 2)
                      for k in range(3)) for r in rows))
    obj, goal = divmod(j, 2)
    from math import hypot
    check(j in range(4) and len(line) == 2 and all(type(v) is int for v in line))
    size = hypot(*line)
    check(150000 <= size <= 400000)
    dx, dy = line if goal == obj else [-v for v in line]
    x, y, z, angle = zip(*(r[obj*4:obj*4+4] for r in rows))
    touch, pads, support, nominal, inter, height = list(zip(*rows))[12:]
    held = [m//4**obj % 4 == 3 for m in pads]
    loss = [t+1 for t in range(280) if not held[t] and z[t] > 10000]
    # Project directly onto the unit line; compare against the integer
    # squared-projection implementation under test, including equality cases.
    along = [(dx*u+dy*v)/size for u,v in zip(x,y)]
    across = [abs(dx*v-dy*u)/size for u,v in zip(x,y)]
    at_home = {i for i,(u,v) in enumerate(zip(x,y),1) if hypot(u,v) <= (20000 if vertical else 15000)}
    airborne = {i for i,(h,s) in enumerate(zip(z,support),1) if 55000 <= h <= 85000 and not s//2**obj % 2}
    stop = at_home if vertical else {i for i,(u,v) in enumerate(zip(along,across),1)
                                     if 65000 <= u <= 95000 and v <= 15000}
    attempts, returns = [], []
    authorized = set()
    longest = 0
    for a, b in intervals(held):
        if b-a < 2:
            continue
        raised = at_home & airborne & set(range(a+3,b+1))
        first = min(raised, default=None)
        high = airborne & set(range(first,b+1)) if first else set()
        authorized.update(high)
        dwell = high & stop
        windows = list(intervals(i in dwell for i in range(1,281)))
        longest = max([longest]+[v-u+1 for u,v in windows])
        held_at = min((u+19 for u,v in windows if v-u >= 19), default=None)
        back = min((i for i in raised if held_at and i >= held_at), default=None)
        low = min((i for i in at_home if back and back < i <= b and abs(z[i-1]) <= 10000), default=None)
        if low:
            returns.append(low)
        attempts.append(dict(start=a, end=b, lifted=first, held=held_at, back=back, low=low))
    outside = set(range(1,281))-at_home
    if not vertical:
        outside -= authorized
        outside.update(i for i,(u,v) in enumerate(zip(along,across),1) if v > 15000 or not -15000 <= u <= 95000)
    quiet = [bool(returns) and t >= returns[0] and not hit and sup == 7 and hh >= 50000 and
             u*u+v*v+w*w <= 15000**2 and turn <= 15000 for t, (u, v, w, turn, hit, sup, hh) in
             enumerate(zip(x, y, z, angle, touch, support, height), 1)]
    homes = list(intervals(quiet))
    done = next((a+19 for a, b in homes if b-a >= 19), None)
    final = all(quiet[-20:])
    by = [r[k:k+4] for k in (0, 4, 8) if k != 4*obj for r in rows]
    shift = max(u*u+v*v+w*w for u, v, w, _ in by)
    turn = max(s[3] for s in by)
    other = sum(m not in (0, 2**obj) for m in touch)
    floating = sum(m not in (7, 7-2**obj) for m in support)
    safe = not (outside or max(angle) > 20000 or max(z) > 85000 or loss or
                shift > 5000**2 or turn > 5000 or floating or any(inter))
    return dict(strict=safe and final and len(attempts) == 1 and other == 0, tolerant=safe and final and other < 3,
                safe=safe, final20=final, nominal20=min(nominal[-20:]) == 7,
                first_lowered=min(returns, default=None), first_done=done, lost_after_done=bool(done) and not final,
                longest_dwell=longest, longest_home=max([0]+[v-u+1 for u, v in homes]), grips=attempts,
                regrasp=len(attempts) > 1, peak_um=max(0, max(z)), angle_mdeg=max(angle),
                forward_um=round(max(0, max(along))), reverse_um=round(max(0, -min(along))),
                cross_um=round(max(across)), outside_ticks=len(outside),
                other_ticks=other, cross_ticks=sum(inter), other_unsupported=floating, bystander_shift_um2=shift,
                bystander_angle_mdeg=turn, high_loss_ticks=len(loss), first_high_loss=min(loss, default=None))


def audit(phase, previous=None):
    p = read('plan.json')
    seal = read(phase+'.seal.json')
    ticket = read(phase+'.release.json')
    raw = gzip.decompress((HERE/(phase+'.json.gz')).read_bytes())
    doc = json.loads(raw)
    check(pin(p) == PLAN and ticket == dict(groups=p['phases'][phase], phase=phase, plan=PLAN, previous=previous))
    check(raw == encode(doc)+b'\n' and pin(doc) == seal['evidence'] and doc['release'] == pin(ticket))
    result = []
    for i, g in zip(ticket['groups'], doc['groups'], strict=True):
        check(i == g['index'] and len(g['screens']) == 4 and len(set(map(pin, g['screens']))) == 1)
        screen = g['screens'][0]
        s = screen['start']
        failed = [label for label, test in [('visibility', min(screen['pixels'][:2]) < 12), ('support', not s['surface']),
                  ('reset_contact', s['contact']), ('shift', s['shift_um'] > 5000), ('rotation', s['angle_mdeg'] > 5000)] if test]
        table = []
        check(len(g['units']) == (0 if failed else 6) == len({r['motion']['commands'] for r in g['units']}))
        for j, r in enumerate(g['units']):
            m = r['motion']
            check(m['key'] == p['groups'][i]['keys'][j] and m['start'] == pin(s) and pin(m) == r['replayed']
                  and m['sim_us'] == 14000000 and (m['commands'] == IDLE) == (j == 5)
                  and all(0 < r[k] < 120000000000 for k in ('wall_ns', 'replay_ns')))
            table.append([judge(m['signals'], role, s['line_um']) for role in range(4)])
        matrix = [[a['strict'] for a in row] for row in table]
        eligible = bool(matrix) and all(cell == (j == k) for j, row in enumerate(matrix) for k, cell in enumerate(row))
        tolerant = [[r['tolerant'] for r in row] for row in table]
        vertical = judge(g['units'][4]['motion']['signals'], 0, s['line_um'], True) if table else None
        eligible = eligible and not any(v for row in tolerant[4:] for v in row) and vertical['strict']
        result.append(dict(index=i, eligible=eligible, screen=screen, excluded=failed, matrix=matrix,
                           tolerant=tolerant, vertical=vertical,
                           nominal=[row[0]['nominal20'] for row in table], own=[row[k] for k, row in enumerate(table[:4])]))
    n = sum(len(r['matrix']) for r in result)
    report = dict(eligible=[r['index'] for r in result if r['eligible']], groups=result, executions=n,
                  replays=n, ticks=280*n, policy_score=None, evidence=pin(doc))
    check(pin(report) == seal['report'])
    return report


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('phase', choices=('pilot', 'rest'))
    cli.add_argument('report_sha256')
    args = cli.parse_args()
    report = audit('pilot')
    if args.phase == 'rest':
        check(len(report['eligible']) >= 2)
        report = audit('rest', pin(report))
    check(pin(report) == args.report_sha256)
    print('independent report', pin(report), 'eligible', report['eligible'], 'replays', report['replays'])
