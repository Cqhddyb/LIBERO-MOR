"""Reconstruct the released forward exam and score from the two raw sessions, without the primary API."""
import argparse
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'codex-250-rua-target-transfer'))
# The independent parent recount has no dependency on the benchmark or any model.
import independent250 as parent
from independent250 import pin, canonical, check, split

ROLES = ('withheld','matched','misbound')
MODEL = 'f292295f527bc31ca5a6103218139ab3093d5eb169a113abfaf369903c4fccc1'
GATE = '5cc1ec6f304921b35dc2068f3772576281d1d3c84ba0ef567b72b7843ba4935f'
SCHEDULE = '88be347994a38926099430a8f16d3c8eb7a5d9c3ab0ba5883e5ccca95b5ebdaf'
LOCK = '8088ef6ddde55d33da190382e2738968c077b8cdafd58c59b5cb1f29f15db9e5'
OUTPUT = '12ef2db14a1efec46988a2d8b6b8a72137be9545706f40c32cf4980ad6190708'


def load(name, expected):
    raw = (HERE/name).read_bytes()
    obj = json.loads(gzip.decompress(raw) if name.endswith('.gz') else raw)
    check(pin(obj) == expected)
    return obj


def prompts(groups, labels):
    rows = []
    for g in groups:
        rows.append([(q,tuple(labels[k] for k in keys))
                     for q,keys in zip(g['prompts'],g['starts'][0]['keys'],strict=True)])
    for block in rows:
        excluded = {split(q)[0] for q,_ in block}
        counts = defaultdict(list)
        for group in rows:
            for q, votes in group:
                target,dest = split(q)
                if target not in excluded:
                    counts[dest].append(votes)
        check(len(counts) == len(excluded) == 2)
        for n,(query,_) in enumerate(block):
            same = block[:2] if n < 2 else block[2:]
            other = block[2:] if n < 2 else block[:2]
            cells = {role:[] for role in ROLES}
            for a,b in [(0,1),(1,0)]:
                intro = ['Choose one controller for a robot on a new table. The controller will execute the entire request. '
                         'The two controllers are named A and B. The following records come from a different table. '
                         'A success means the final placement was sustained without finger contact.',
                         'Other objects: successes / attempts by destination']
                for dest, votes in sorted(counts.items()):
                    tally = list(map(sum,zip(*votes)))
                    intro.append(f'{dest}: A {tally[a]}/{len(votes)}, B {tally[b]}/{len(votes)}')
                for role in ROLES:
                    lines = intro+['Two example requests:']
                    for j in (0,1):
                        text = (other if role == 'withheld' else same)[j][0]
                        labels_ab = ['succeeded' if v else 'failed' for v in (same if role == 'matched' else other)[j][1]]
                        lines.append(f'{text}: A {labels_ab[a]}, B {labels_ab[b]}')
                    lines.extend(['New request: '+query,'Which controller is more likely to succeed? Answer with A or B only.'])
                    cells[role].append(pin({'text':'\n'.join(lines)}))
            yield cells


def answers(schedule):
    tokens, letters, ties, rows = set(), {}, set(), []
    for key, filename, stamp in [
        (None, 'gate.json','63870ec11cf1e1946181fde64c00727f760ce580ccbe8a9e0c942deac6c1828e'),
        ('pilot','pilot.json','cc0a4f445a1e81bdd2114ef2ca57d6e27b88681d23c96ce2a747a2e7f4c864df'),
        ('rest','rest.json.gz','7881f78c197db32780079a487045c15c7f75636d7ab38978ec06b41fdebdf345')]:
        raw = load(filename,stamp)
        gate = raw['gate']
        check(pin(gate['profile']) == MODEL and gate['ids'] == [32,33] and len(gate['checks']) == 2)
        for probe in gate['checks']:
            check(pin(dict(ids=gate['ids'],profile=gate['profile'],probe=dict(probe,local_ns=0))) == GATE)
        order = schedule[key] if key else []
        check(raw['order'] == pin(order))
        for q,row in zip(order,raw['calls'],strict=True):
            w = row['worker']
            check(q == w['question'] and q not in letters and w['token_digest'] not in tokens)
            tokens.add(w['token_digest'])
            u,v = w['logits']
            check(math.isfinite(u) and math.isfinite(v) and w['tie'] == (u == v))
            check(0 < w['input_tokens'] <= 512 and 0 < w['local_ns'] <= row['wait_ns'])
            letters[q] = 'B' if v > u else 'A'
            check(letters[q] == w['letter'])
            if u == v:
                ties.add(q)
            rows.append(dict(question=q,logits=[u,v],local_ns=w['local_ns'],wait_ns=row['wait_ns']))
    receipts = dict(schema='rua-two-controller-logits-v1',worker=MODEL,schedule=SCHEDULE,calls=rows)
    check(len(rows) == 1366 and load('answers.json.gz',pin(receipts)) == receipts)
    cost = dict(unique=len(rows),local_ns=sum(r['local_ns'] for r in rows),wait_ns=sum(r['wait_ns'] for r in rows))
    chosen = [{name:[int(letters[x]=='B'),int(letters[y]=='A')] for name,(x,y) in p.items()}
              for p in schedule['positions']]
    same = {r:sum(u[r][0]==u[r][1] for u in schedule['positions']) for r in ROLES}
    same_roles = sum(u['matched']==u['misbound'] for u in schedule['positions'])
    size = len(chosen)*6
    coverage = dict(test_requests=len(chosen),logical=size,calls=len(rows),reuse=size-len(rows),
                    pilot=len(schedule['pilot']),rest=len(schedule['rest']),same_binding_payload=same,
                    same_matched_misbound=same_roles)
    result = dict(schedule=SCHEDULE,worker=MODEL,evidence=pin(receipts),replies=pin(letters),ties=sorted(ties),
                  choices=chosen,cost=cost,coverage=coverage)
    check(canonical(result) == canonical(load('selection.json',LOCK)))
    return result


def compare(rows, old, new):
    changes = [0,0,0,0]
    for (_,pair,_),i,j in zip(rows,old,new,strict=True):
        changes[2*pair[i]['strict']+pair[j]['strict']] += 1
    return dict(neither=changes[0],gain=changes[1],loss=changes[2],retained=changes[3],
                switched=sum(i!=j for i,j in zip(old,new,strict=True)))


def consistency(rows, name, positions, selection):
    ties = set(selection['ties'])
    events = []
    for i,(_,pair,_) in enumerate(rows):
        x,y = positions[i][name]
        a,b = selection['choices'][i][name]
        check(x!=y or a!=b)
        wins = [j for j,c in enumerate(pair) if c['strict']]
        key = None if len(wins)!=1 else (a in wins,b in wins)
        events.append((x==y, x in ties or y in ties, a==b, key))
    def detail(items):
        bins = Counter(e[3] for e in items if e[3] is not None)
        n, yes = sum(bins.values()),bins[True,True]
        flips = sum(not e[2] for e in items)
        return dict(n=len(items),stable=len(items)-flips,changed=flips,one=n,both_right=yes,
                    both_wrong=bins[False,False],left_binding_only=bins[True,False],right_binding_only=bins[False,True],
                    robust_rate=yes/n if n else None)
    return dict(same_input=sum(e[0] for e in events),any_tie=sum(e[1] for e in events),
                same_and_tie=sum(e[0] and e[1] for e in events),all=detail(events),
                distinct_without_ties=detail([e for e in events if not any(e[:2])]))


def rebuild():
    schedule = load('schedule.json',SCHEDULE)
    source = load('source.json',schedule['source'])
    plan = parent.load('plan.json',parent.P)
    positions, pilot = [], set()
    for route in plan['routes']:
        cells = list(prompts(route['groups'],source))
        pilot.update(q for pair in cells[0].values() for q in pair)
        positions.extend(cells)
    all_ids = {q for c in positions for pair in c.values() for q in pair}
    check(positions == schedule['positions'] and sorted(pilot) == schedule['pilot'] and
          sorted(all_ids-pilot) == schedule['rest'] and schedule['plan'] == parent.P)
    selected = answers(schedule)
    # No exam results used in reconstructing any prompt or action above.
    ledger = parent.load('outcomes.json.gz',parent.E)['outcomes']
    decisions = parent.load('choices.json',parent.C)
    keys = [k for route in plan['routes'] for g in route['groups'] for pair in g['starts'][0]['keys'] for k in pair]
    check(len(set(keys)) == len(keys) == 496 and source == {k:ledger[k]['strict'] for k in keys})
    rows = []
    for r,d in zip(plan['routes'],decisions['routes'],strict=True):
        rows.extend(parent.determine(r['groups'],0,ledger,d['forward'])[0])
    baseline = parent.aggregate(rows)
    check(baseline == parent.rebuild()['forward']['total'] and len(rows) == len(positions) == 248)
    sides = {}
    for side,key in enumerate(('A_is_left','A_is_right')):
        votes = {name:[row[name][side] for row in selected['choices']] for name in ROLES}
        actual = [(q,p,[votes[r][i] for r in ROLES]+[0,1]) for i,(q,p,_) in enumerate(rows)]
        sides[key] = card = parent.aggregate(actual)
        for col,name in enumerate(ROLES):
            card['policies'][name]['vs_copy_rule'] = compare(rows,[u[col] for _,_,u in rows],votes[name])
        card['matched_vs_misbound'] = compare(rows,votes['misbound'],votes['matched'])
    return dict(plan=parent.P,schedule=SCHEDULE,worker=MODEL,selection=LOCK,physical=parent.E,
                cost=selected['cost'],unique_ties=len(selected['ties']),coverage=selected['coverage'],
                baseline=baseline,bindings=sides,paired={r:consistency(rows,r,positions,selected) for r in ROLES})


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--emit',action='store_true')
    card = rebuild()
    check(canonical(card) == canonical(load('card.json',OUTPUT)))
    print(canonical(card).decode() if parser.parse_args().emit else 'verified '+pin(card))
