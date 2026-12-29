"""No suite imports: enumerate commands on each original timeline, then compare to the card."""
from hashlib import sha256
import gzip
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent/'codex-150-rua-live-budget'
EXPECTED = {'development':'bb32a1d274432c1458707eb9a1aeb02f691eb288202eee4030d28a4023bb3d13',
            'transfer':'3daa0f536761f2d4f1cb1eb309f787061356e59656e53a961e77d9fe3f1ffc82'}


def check(ok):
    if not ok:
        raise ValueError('inconsistent original grant timeline')


def digest(d):
    return sha256(json.dumps(d, sort_keys=True, separators=(',',':'), allow_nan=False).encode()).hexdigest()


def count(row, offset):
    n, choice = row['ticks'], row['decision']
    check(choice in ('RETRACT','RETRY') and offset <= n <= 280)
    direct = set(range(241,261)) if choice == 'RETRY' else set()
    ack = set(range(1,n+1))
    check(len(direct & ack) == row['direct'])
    blocks = [set(range(i,i+10)) for i in range(offset+1,281,10)]
    skills = [s for s in blocks if s.isdisjoint(direct)]
    all_ticks, skill_ticks = set().union(*blocks), set().union(*skills)
    complete = [s for s in skills if s <= ack]
    partial = [s & ack for s in skills if s & ack and not s <= ack]
    issued = row['grants'] - (24 if offset else 0)
    check(issued == len(complete)+len(partial) and row['grants'] == row['returns'])  # these runs only
    not_sent = [s for s in skills if not s & ack]
    return dict(planned_ticks=len(all_ticks), acknowledged_ticks=len(all_ticks & ack),
                missing_ticks=len(all_ticks - ack), planned_direct_ticks=len(direct & all_ticks),
                direct_ticks=len(direct & all_ticks & ack), planned_skill_ticks=len(skill_ticks),
                skill_ticks=len(skill_ticks & ack), planned_grants=len(skills), issued=issued,
                not_issued=len(not_sent), zero_ticks=0, partial=len(partial), full=len(complete),
                partial_ticks=sum(map(len, partial)), missing_unissued_ticks=sum(map(len, not_sent)),
                missing_issued_ticks=sum(10-len(s) for s in partial))


def verify():
    doc = json.loads((HERE/'card.json').read_bytes())
    check(set(doc['splits']) == set(EXPECTED))
    for split, pin in EXPECTED.items():
        raw = ((SOURCE/'pilot.json').read_bytes() if split == 'development' else
               gzip.decompress((SOURCE/'transfer.json.gz').read_bytes()))
        original = json.loads(raw)
        check(digest(original) == pin)
        source = original['rows']
        entry = doc['splits'][split]
        result = entry['result']
        check(result['pairs'] == result['same_decision'] == len(source)//2 and
              result['plan'] == digest(entry['plan']) and result['ledger'] == digest(entry['ledger']))
        check(len(result['trials']) == len(source) and result['task_score'] is None and
              not result['callback_identity_checked'] and not result['callback_timing_checked'])
        cases, stops = {}, []
        for raw, row in zip(source, entry['ledger']['rows'], strict=True):
            s, p = raw['physics']['spec'], raw['physics']['primary']
            side = {'repeat':'left','cache':'right'}[s['camera']]
            key = s['key']
            root = cases.setdefault((s['layout'],s['fault']), {})
            check(side not in root and row['key'] == key and row['evidence'] == digest(raw))
            root[side] = p
            expected = dict(key=key, decision=p['decision'], returns=p['returns'], all=count(p,0), after=count(p,240))
            check(digest(result['trials'][key]) == digest(expected))
            if p['ticks'] < 280:
                stops.append(dict(key=key, side=side, end=p['end'], ticks=p['ticks'], strict=None))
        check(stops == entry['stops'])
        check(all(x['left']['decision'] == x['right']['decision'] for x in cases.values()))
        diffs = [x['right']['ticks'] - x['left']['ticks'] for x in cases.values()]
        check(result['paired'] == dict(more=sum(v>0 for v in diffs), equal=diffs.count(0),
              fewer=sum(v<0 for v in diffs), after_ticks_right_minus_left=sum(diffs)))
        for side in ('left','right'):
            arm = result['sides'][side]
            check(arm['trials'] == len(cases) and arm['returns'] == sum(x[side]['returns'] for x in cases.values()))
            for k, off in [('all',0),('after',240)]:
                items = [count(x[side],off) for x in cases.values()]
                check(arm[k] == {field:sum(r[field] for r in items) for field in items[0]})
    return digest(doc)


if __name__ == '__main__':
    print(verify())
