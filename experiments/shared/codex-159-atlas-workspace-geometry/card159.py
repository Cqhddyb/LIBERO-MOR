"""Rebuild the matched geometry screen from all handovers, including every exclusion."""
from __future__ import annotations

from gate159 import HERE, ROOMS, art, encode, need, read, report, roster, sha

PILOT = '1bea88ce65b75c6e284aecbf41fb805556acf774b4a72a6b73b820f41811f07f'
REST = 'd8a74d82c0d7fe63b2eb1c36465e937570bb1c066d181380a8cff9b74e84abd7'


def evidence():
    return read(HERE/'pilot.json',PILOT)+read(HERE/'rest.json',REST)


def build():
    rows = evidence()
    card = report(rows)
    for group in card['groups']:
        n = group['group']*3
        group['q0_equal'] = len({encode(r['body']['reset']['state']['q0']) for r in rows[n:n+3]})==1
    for (s,_),row,d in zip(roster(),rows,card['detail'],strict=True):
        q = row['body']['reset']['state']['q30']
        truth = art.joint_truth(q)
        d['unmet_initial'] = [op for op in s.initial() if not truth[op]]
    for room in ROOMS[1:]:
        data = [g['relative_to_main_m'][room] for g in card['groups']]
        card['by_room'][room]['offset_range_mm_vs_main'] = {
            k:[[round(min(col)*1000,6), round(max(col)*1000,6)] for col in zip(*(x[k] for x in data),strict=True)]
            for k in data[0]}
    return card


def check():
    doc = build()
    need(encode(doc)==encode(read(HERE/'card.json')), 'changed geometry card')
    return doc


def display(doc):
    print('159 | neutral handovers', len(doc['detail']), '| old / strict',
          {k:(v['legacy'],v['strict']) for k,v in doc['by_room'].items()},
          '| complete triples', doc['eligible_groups'], '| no active control')


if __name__=='__main__':
    result = check()
    display(result)
    print(sha(encode(result)+b'\n'))
