"""Rebuild the complete drawer pilot report independently, from quantized signals only."""
import gzip
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAN = '30adbab7324fbee493992232d88e71dd2de9cf1ad8dcc2a7ce81b60f8ab6524d'
EVIDENCE = '51d13ca8cb9c94e946d89ac9447d7a585a8014da5faf7af43e67fdb9f8d94354'
REPORT = '5bb5c97afc999cfdd42bcae37df127d1ced86448ae30ab72d540e0e15ced251d'


def digest(value):
    data = json.dumps(value, sort_keys=True, allow_nan=False, separators=(',', ':')).encode('ascii')
    return hashlib.sha256(data).hexdigest()


def check(ok):
    if not ok:
        raise ValueError('pilot audit mismatch')


def read(name):
    return json.loads((HERE / name).read_bytes())


def judge(q, rows, target):
    check(len(rows) == 280 and all(len(r) == 8 and all(type(n) is int for n in r) for r in rows))
    top, middle, lower, distance, angle, mask, supported, native = zip(*rows)
    touching = [i for i, bits in enumerate(mask) if bits % 2]
    other = sum(bits >= 2 for bits in mask)
    past = (q[0],) + top[:-1]
    travel = sum(top[i] - past[i] for i in touching)
    real = bool(touching) and travel >= 20000
    safe = (max(abs(x-q[1]) for x in middle) <= 5000 and max(abs(x-q[2]) for x in lower) <= 5000
            and max(distance) <= 5000 and max(angle) <= 5000 and min(supported) == 1)
    hits = [-(target+12000) <= x <= -(target-12000) for x in top]
    first = hits.index(True)+1 if any(hits) else None
    clear = next((t for t in range(20,281) if all(hits[t-20:t]) and not any(mask[t-20:t])), None)
    achieved = real and safe and all(hits[-20:]) and max(mask[-20:]) == 0
    return dict(strict=achieved and other == 0, low_impact=achieved and other < 3,
                first_touch=touching[0]+1 if touching else None, first_hit=first,
                first_clear20=clear, hit_then_left=first is not None and False in hits[first:],
                end_hit=hits[-1], held20=all(hits[-20:]), clear20=max(mask[-20:]) == 0,
                final_error_um=-(top[-1]+target), progress_um=travel, push=real, other_ticks=other,
                movement_safe=safe, native_guard20=min(native[-20:]) == 1)


def audit():
    plan = read('plan.json')
    ticket = read('pilot.release.json')
    doc = json.loads(gzip.decompress((HERE/'pilot.json.gz').read_bytes()))
    check(digest(plan) == PLAN and ticket == dict(groups=[0,1],phase='pilot',plan=PLAN,previous=None))
    check(digest(doc) == EVIDENCE and doc['release'] == digest(ticket) and len(doc['groups']) == 2)
    groups = []
    for i, triplet in enumerate(doc['groups']):
        rows = []
        screen = triplet[0]['screen']
        check(screen['pixels'][0] >= 64 and screen['pixels'][1] >= 32)
        for j, (unit, label) in enumerate(zip(triplet, ('five','ten','idle'), strict=True)):
            data = unit['motion']
            check(screen == unit['screen'] and data['start'] == digest(screen['start']))
            check(data['key'] == plan['groups'][i]['keys'][j] and data['sim_us'] == 14000000)
            check(digest(data) == unit['replayed'])
            trace = data['signals']
            grades = [judge(screen['start']['q_um'], trace, t) for t in (50000,100000)]
            rows.append(dict(arm=label,grades=grades))
            flags = [sum(bool(r[5] & bit) for r in trace) for bit in (2,4,8,16)]
            print(i, label, 'end_um', -trace[-1][0], 'minimum_um', -max(r[0] for r in trace),
                  'other [middle, bottom, case, butter]', flags, 'native_ticks', sum(r[7] for r in trace))
        excluded = [rows[j]['arm'] for j in (0,1) if not rows[j]['grades'][j]['strict']
                    or rows[j]['grades'][1-j]['strict']]
        if any(g['strict'] for g in rows[2]['grades']):
            excluded.append('idle')
        groups.append(dict(eligible=not excluded, excluded=excluded, index=i, screen=screen, rows=rows))
    card = dict(attempts=6, replays=6, ticks=1680, candidate_groups=2, groups=groups,
                policy_score=None, eligible=sum(g['eligible'] for g in groups))
    check(digest(card) == REPORT and read('pilot.seal.json') == dict(evidence=EVIDENCE,report=REPORT))
    print('independent report', digest(card), 'eligible', card['eligible'])


if __name__ == '__main__':
    audit()
