"""No repository imports. Verify the two fixed projections by enumerating whole-roster completions."""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIN = 'b8264fca6910519ae1f9bbfc1bf43d1e208dd6e03019ea913e4030cf885210fa'


def check(ok):
    if not ok:
        raise ValueError('inconsistent paired outcomes')


def pin(x):
    return sha256(json.dumps(x,allow_nan=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def enumerate_bounds(pairs):
    """Deliberately exponential; use on tiny controls only."""
    flat = [item for pair in pairs for item in pair]
    holes = [i for i,k in enumerate(flat) if k is None]
    check(0 < len(pairs) and len(holes) <= 12)
    stats = []
    for answer in product((False,True),repeat=len(holes)):
        filled = flat[:]
        for i,value in zip(holes,answer,strict=True):
            filled[i] = value
        left = {i for i,y in enumerate(filled[::2]) if y}
        right = {i for i,y in enumerate(filled[1::2]) if y}
        stats.append(dict(left=len(left),right=len(right),gained=len(right-left),lost=len(left-right),
                          changed=len(right^left),net=len(right)-len(left)))
    return dict(n=len(pairs),**{k:[min(s[k] for s in stats),max(s[k] for s in stats)] for k in stats[0]})


def classify(row):
    cost = row['cost']
    report = cost['final']
    y = cost['strict']
    check((y is None) == (cost['ticks'] < 280))
    valid = report is not None and report['status'] == 'received'
    check(valid == (cost['wall_ns'] < 14_000_000_000))  # Fixed archive only, not a law of new submissions.
    if valid:
        check(report['choice'] in ('DONE','FAILED'))
        case = {(True,'DONE'):'true_done',(False,'DONE'):'false_done',
                (True,'FAILED'):'missed_success',(False,'FAILED'):'true_failed'}[y, report['choice']]
    elif y is None:
        case = 'truncated'
    else:
        case = 'success_unreported' if y else 'failure_unreported'
    return dict(physical=y,complete=y is not None,accepted=valid,verified_done=case=='true_done',
                strict_in_time=y is True and row['control_ns'] < 14_000_000_000,label=case)


def verify_group(pairs,report):
    for field in ('physical','complete','accepted','verified_done','strict_in_time','physical_common'):
        v = 'physical' if field == 'physical_common' else field
        selected = [(a[v],b[v]) for a,b in pairs if field != 'physical_common' or a['complete'] and b['complete']]
        check((enumerate_bounds(selected) if selected else None) == report[field])
    check(Counter(a['label']+'->'+b['label'] for a,b in pairs) == report['transitions'])
    check(Counter(b['label'] for a,b in pairs if b['accepted'] and not a['accepted']) == report['newly_accepted'])
    check(Counter(a['label'] for a,b in pairs if a['accepted'] and not b['accepted']) == report['no_longer_accepted'])


def verify():
    all_data = {}
    for split,n in [('development',2),('transfer',8)]:
        data = all_data[split] = {k:json.loads((HERE/f'{split}-{k}.json').read_bytes())
                                  for k in ('plan','ledger','card')}
        plan,ledger,card = (data[k] for k in ('plan','ledger','card'))
        check(pin(plan) == ledger['plan'] == card['plan'] and pin(ledger) == card['ledger'])
        check(len(plan['pairs'])==n and len({row['case'] for row in plan['pairs']}) == n)
        by_key = {row['cost']['key']:row for row in ledger['rows']}
        check(len(by_key)==len(ledger['rows'])==2*n and len({v['evidence'] for v in by_key.values()})==2*n)
        pairs = []
        order = []
        for p in plan['pairs']:
            order.append(p['first'])
            left,right = by_key[p['left']],by_key[p['right']]
            check(left['case']==right['case']==p['case'] and left['service']==plan['left'] and
                  right['service']==plan['right'] and left['judge']==right['judge']==plan['judge'])
            pairs.append((classify(left),classify(right)))
        verify_group(pairs,card['paired'])
        for j,side in enumerate(('left','right')):
            verify_group([pair for i,pair in enumerate(pairs) if order[i]==side],card['by_first'][side])
            rows = [by_key[p[side]] for p in plan['pairs']]
            check(card[side]['labels']==Counter(pair[j]['label'] for pair in pairs))
            for k in ('direct_ticks','grants','returns'):
                check(sum(r[k] for r in rows) == card[side][k])
            for k in ('ticks','wall_ns','camera_ns','call_ns'):
                check(sum(r['cost'][k] for r in rows) == card[side]['clock']['totals'][k])
    check(pin(all_data)==PIN)
    return PIN


if __name__=='__main__':
    print(verify())
