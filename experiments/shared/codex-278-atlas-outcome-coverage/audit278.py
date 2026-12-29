"""Independent recount from the portable records, grouping literal predicates and actual requests."""
from collections import Counter, defaultdict
from fractions import Fraction
import gzip
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOCKS = {'plan.json.gz':'4c572ffe7338d5bd293e898eade8fc927115579da34744743e27577789dd9f54',
         'events.json.gz':'34b865a29b442a2c5ea99ea5c4ac373f60f4ea9a7c3c2707beefcd9d5eae7590',
         'card.json':'3040236975f01888e82107c2bf9efe09d334006216ff22f24a26965f1c97836e'}


def check(condition):
    if not condition:
        raise ValueError('mismatch in frozen panel')


def load(name):
    raw = (HERE/name).read_bytes()
    raw = gzip.decompress(raw) if name.endswith('.gz') else raw.replace(b'\r\n',b'\n')
    check(raw[-1:]==b'\n' and sha256(raw[:-1]).hexdigest()==LOCKS[name])
    return json.loads(raw)


def check_panel(rows,table):
    total = len(rows)
    targets = defaultdict(set)
    for r in rows:
        targets[r['goal']].add(r['arena'])
    check(total==table['requests'] and len(targets)==table['meanings'])
    names = ('molmo','tbd')
    for name in names:
        p = table['by_peer'][name]['process']
        events = [r[name] for r in rows]
        first = [e for e in events if e['first']]
        hold = [e for e in first if e['strict20'] is True]
        check(p['ever_strict']['yes']==len(first) and p['lost_by_end']['yes']==sum(not e['strict'] for e in first))
        check(p['strict20']['yes']==len(hold) and p['lost_after_strict20']['n']==len(hold)
              and p['lost_after_strict20']['yes']==sum(not e['strict'] for e in hold))
        check(p['strict20']['n']==sum(e['first']['ticks']+20<=e['full']['ticks'] for e in first)
              and p['insufficient_followup']==len(first)-p['strict20']['n'])
        for k in ('strict','tolerant','other_run3'):
            check(p[k]['n']==total and p[k]['yes']==sum(e[k] for e in events))
        if p['tolerant_tags'] is not None:
            check(all(n==sum(e['quality'][k] and e['tolerant'] for e in events) for k,n in p['tolerant_tags'].items()))
        for section in ('first','full'):
            c = [e[section] for e in events if e[section]]
            value = p[section]
            if not c:
                check(value is None)
                continue
            check(value['episodes']==len(c) and all(value[k]==sum(r[k] for r in c) for k in c[0]))
            check(value['sim_ns']==value['ticks']*10**9//20 and
                  value['wall_minus_sim_ns']+value['sim_ns']==value['wall_ns'])
    for m in ('strict','tolerant'):
        pair, = table['paired']
        check((pair['left'],pair['right'])==names)
        sets,by_surface,by_goal = [],[],[]
        for name in names:
            passed = [r for r in rows if r[name][m]]
            sets.append({r['request_id'] for r in passed})
            by_surface.append({(r['goal'],r['arena']) for r in passed})
            by_goal.append({r['goal'] for r in passed})
            counts = Counter((r['goal'],r['arena']) for r in rows)
            avg = sum(Fraction(1,counts[r['goal'],r['arena']]*len(targets[r['goal']])) for r in passed)
            avg = Fraction(avg,len(targets))
            tab = table['by_peer'][name]['coverage'][m]
            check(avg==Fraction(*tab['exact']) and tab['any_request']['yes']==len(by_goal[-1]))
            repeated = {g for g,s in targets.items() if len(s)>1}
            missed = {r['goal'] for r in rows if not r[name][m]}
            repeated_passed = {g for g in repeated if all((g,w) in by_surface[-1] for w in targets[g])}
            check(tab['repeat_each_surface']['n']==len(repeated) and
                  tab['repeat_each_surface']['yes']==len(repeated_passed) and
                  tab['repeat_every_request']['yes']==len(repeated-missed))
        overlap = len(sets[0]&sets[1])
        check(pair['requests'][m]==dict(both=overlap,left_only=len(sets[0])-overlap,
              right_only=len(sets[1])-overlap,neither=total-len(sets[0]|sets[1])))
        same = {r['goal'] for r in rows if r['request_id'] in sets[0]&sets[1]}
        same_area = {g for g,_ in by_surface[0]&by_surface[1]}
        check(pair['meanings'][m]==dict(same_request=len(same),same_surface_different_requests=len(same_area-same),
              different_surfaces=len((by_goal[0]&by_goal[1])-same_area),left_only=len(by_goal[0]-by_goal[1]),
              right_only=len(by_goal[1]-by_goal[0]),neither=len(targets.keys()-by_goal[0]-by_goal[1])))
    return {k:len({r['goal'] for r in rows if len(targets[r['goal']])==k}) for k in range(1,7)}


def verify():
    plan,log,card = [load(k) for k in LOCKS]
    rows = {r['request_id']:dict(r,goal=frozenset(tuple(a) for a in r['predicates'])) for r in plan['requests']}
    check(len(rows)==1494 and log['plan']==card['roster']==LOCKS['plan.json.gz']
          and card['observations']==LOCKS['events.json.gz'])
    for name,events in log['observations'].items():
        check(len(events)==len(rows)==len({e['request'] for e in events}))
        for e in events:
            rows[e['request']][name] = e
    check(len({r['molmo']['reset'] for r in rows.values()})==300 and
          all(r['molmo']['reset']==r['tbd']['reset'] for r in rows.values()))
    for label,n in [('single',1),('dual',2)]:
        block = [r for r in rows.values() if len(r['goal'])==n]
        freq = check_panel(block,card[label])
        for arena,sub in card[label]['by_surface'].items():
            check_panel([r for r in block if r['arena']==arena],sub)
        print(label,'goals by number of tested surfaces',freq)
    for tag,destinations in [('shared',1),('split',2)]:
        check_panel([r for r in block if len({g[-1] for g in r['goal']})==destinations],card[tag])


if __name__=='__main__':
    verify()
