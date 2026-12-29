"""Rebuild the frozen assignment and all reported cells. Python 3.10+, no benchmark imports."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
P = '7ffe8f43d116769fa320e70808da8740a6caa631ac6d5400e048607192b5891f'
E = '2560ab927c70994bc97cf3b519bae98f5235c50807732867725fa93184b3a1d2'
C = 'd4d00a95808b4be595d71395c042e24f51524fff1f8628ac74857d80d97d94c7'
NAMES = ('withheld','matched','misbound','left','right')


def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(',',':'), allow_nan=False).encode('ascii')


def pin(x):
    return hashlib.sha256(canonical(x)).hexdigest()


def check(ok):
    if not ok:
        raise ValueError('different registration, selection or counts')


def load(filename, expected):
    data = (HERE/filename).read_bytes()
    x = json.loads(gzip.decompress(data) if filename.endswith('.gz') else data)
    check(pin(x) == expected)
    return x


def split(prompt):
    a, b = prompt[8:].rsplit(' the ', 1)
    return a[:-3], a[-2:]+' the '+b


def determine(groups, source, results, release):
    # Histograms of positive returns by requested name, destination and policy.
    rows = []
    for g in groups:
        for text, keys in zip(g['prompts'], g['starts'][source]['keys'], strict=True):
            rows.append([text, results[keys[0]]['strict'], results[keys[1]]['strict']])
    examples = 0
    test = []
    for i, (group, saved) in enumerate(zip(groups, release, strict=True)):
        quartet = rows[4*i:4*i+4]
        excluded = {split(q)[0] for q, _, _ in quartet}
        bg = [item for item in rows if split(item[0])[0] not in excluded]
        check(len(excluded) == 2 and len({split(e[0])[0] for e in bg}) == 8)
        votes = defaultdict(lambda: [0,0])
        for q, a, b in bg:
            votes[split(q)[1]][0] += a
            votes[split(q)[1]][1] += b
        n = 0
        for j, (q, a, b) in enumerate(quartet):
            default = votes[split(q)[1]]
            fallback = default.index(max(default))
            same = int(b) if a != b else fallback
            _, x, y = quartet[(j+2)%4]
            wrong = int(y) if x != y else fallback
            n += a != b
            picks = [fallback, same, wrong, 0, 1]
            check([saved['choices'][name][j] for name in NAMES[:3]] == picks[:3])
            alternatives = [results[key] for key in group['starts'][1-source]['keys'][j]]
            test.append((q, alternatives, picks))
        check([saved['source_discordant'], saved['n'], saved['background']] == [n,len(bg),pin(bg)])
        examples += n
    check(examples > 0)
    return test, examples


def rate(n, count):
    return {'yes':count, 'n':n, 'rate':count/n if n else None}


def aggregate(rows, details=True):
    n = len(rows)
    h = Counter(sum(r['strict'] for r in pair) for _,pair,_ in rows)
    z = dict(n=n, one=h[1], both=h[2], neither=h[0], strict_ceiling=rate(n,n-h[0]), policies={})
    for col, name in enumerate(NAMES):
        wins, initial, texts, supported = set(), set(), set(), set()
        total = Counter()
        for i, (q, pair, assignments) in enumerate(rows):
            texts.add(q)
            baseline, chosen = assignments[0], assignments[col]
            current = pair[chosen]
            if pair[baseline]['strict']:
                initial.add(i)
            if current['strict']:
                wins.add(i)
                supported.add(q)
            total['switch'] += baseline != chosen
            total['right'] += chosen
            total['follow'] += current['strict20'] is not None
            total.update({k:v for k,v in current.items() if v is not None})
        z['policies'][name] = record = dict(strict=rate(n,len(wins)), right=total['right'],
              hit_if_one=rate(h[1],len(wins)-h[2]), missed=n-h[0]-len(wins),
              vs_withheld=dict(switched=total['switch'], retained=len(wins & initial),
                          gain=len(wins-initial), loss=len(initial-wins), neither=n-len(initial|wins)))
        if details:
            record.update(strict20=rate(total['follow'],total['strict20']),
                          lost_by_end=rate(total['ever_strict'],total['ever_strict']-len(wins)),
                          meanings=rate(len(texts), len(supported)), sim_s=14*n)
            for k in ('wall_ns','blocked_ns','calls'):
                record[k] = total[k]
            for k in ('ever_strict','tolerant','first_pass','other_run3','with_regrasp','with_light_contact'):
                record[k] = rate(n,total[k])
    return z


def rebuild():
    plan = load('plan.json',P)
    archive = load('outcomes.json.gz',E)
    decisions = load('choices.json',C)
    data = archive['outcomes']
    all_keys = [k for route in plan['routes'] for g in route['groups'] for s in g['starts'] for row in s['keys'] for k in row]
    check(len(all_keys) == len(data) == 992 and set(all_keys) == set(data))
    check(archive['plan'] == decisions['plan'] == P and decisions['receipt'] == E)
    report = dict(plan=P, receipt=E, choices=C)
    for side, label in enumerate(('forward','reverse')):
        tests, tables = [], {}
        for route, saved in zip(plan['routes'], decisions['routes'], strict=True):
            cases, n = determine(route['groups'], side, data, saved[label])
            tests.extend(cases)
            tables[route['rooms'][1-side]] = dict(source=route['rooms'][side], starts=len(cases)//4,
                                                  source_discordant=n, test=aggregate(cases))
        check(len(tests) == 248)
        report[label] = dict(total=aggregate(tests), by_test_room=tables)
        for dim, field in enumerate(('by_target','by_receiver')):
            labels = {split(q)[dim] for q, _, _ in tests}
            report[label][field] = {k:aggregate([row for row in tests if split(row[0])[dim]==k],False) for k in labels}
    return report


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--emit', action='store_true')
    answer = rebuild()
    if ap.parse_args().emit:
        print(canonical(answer).decode('ascii'))
    else:
        check(canonical(answer) == canonical(json.loads((HERE/'card.json').read_bytes())))
        print('verified', pin(answer))
