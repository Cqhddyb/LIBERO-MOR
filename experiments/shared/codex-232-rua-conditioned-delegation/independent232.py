"""Independent count on the published forks, without the main dynamic program.

Enumerate only the decision-sensitive returns. Count all completions on the
remaining labelled states by a multinomial coefficient. Small panels only.
"""
from collections import Counter
from fractions import Fraction
from itertools import product
import json
from math import factorial, prod
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARMS = ('hold','a','b')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(d, name):
    return json.loads((d / name).read_bytes())


def reference(rows, words, metric):
    source, = {r['source'] for r in rows.values()}
    convert = {'hold':'hold', 'same':source, 'switch':'a' if source == 'b' else 'b'}
    choices = {k:convert[words[k]] for k in rows}
    counts = Counter(choices.values())
    varies = [r for r in rows.values() if len({r[a][metric] for a in ARMS}) > 1]
    flat_wins = sum(all(r[a][metric] for a in ARMS) for r in rows.values())
    require(len(varies) <= 11, 'not the registered small panel')
    blanks = len(rows) - len(varies)
    hist = Counter()
    for seq in product(ARMS, repeat=len(varies)):
        left = [counts[a] - seq.count(a) for a in ARMS]
        if min(left) < 0:
            continue
        wins = flat_wins + sum(v[a][metric] for a,v in zip(seq, varies, strict=True))
        hist[wins] += factorial(blanks) // prod(factorial(n) for n in left)
    actual = sum(rows[k][a][metric] for k,a in choices.items())
    calls = sum(rows[k][a]['calls'] for k,a in choices.items())
    return hist, actual, calls


def match(row, hist, actual, calls):
    require(row['histogram'] == {str(k):v for k,v in hist.items()} and row['successes'] == actual
            and row['skill_calls'] == calls and row['assignments'] == sum(hist.values()) and
            row['minimum'] == min(hist) and row['maximum'] == max(hist) and
            row['shortfall'] == max(hist) - actual, 'reallocation disagreement')
    mean = Fraction(sum(k*n for k,n in hist.items()), sum(hist.values()))
    require(Fraction(**row['uniform']) == mean and Fraction(**row['above_uniform']) == actual-mean,
            'incorrect mean')


def audit():
    history = read(HERE.parent / 'codex-197-rua-reoffer-at-return', 'plan.json')['anchors']
    out = read(HERE.parent / 'codex-199-rua-crossover-retry', 'card.json')['paired']['by_return']
    panels = read(HERE / 'card.json')['panels']
    sources = {'2b':HERE, '8b':HERE.parent / 'codex-200-rua-three-way-delegation'}
    checked = 0
    for agent, folder in sources.items():
        maps = read(folder, 'actions.json')['actions']['decisions']
        for menu, words in maps.items():
            require(words.keys() == out.keys(), 'different branch set')
            for g, n in [('all',46), ('matched_origin',32)]:
                subset = {r['receipt']:r for i,r in enumerate(history) if i not in (42,43)
                          and (g == 'all' or r['matched_origin'])}
                require(len(subset) == n and subset.keys() <= words.keys(), 'different source set')
                result = panels[g][menu][agent]
                if 'invalid' in words.values():
                    require(result is None, 'invalid projection')
                    continue
                for m in ('strict','supported'):
                    refs = []
                    for arm, label in [('a','tbd'), ('b','molmo')]:
                        sub = {k:out[k] for k,r in subset.items() if r['source'] == label}
                        require(len(sub) == n//2, 'missing group')
                        refs.append(reference(sub, words, m))
                        match(result['by_source'][arm][m], *refs[-1])
                        checked += 1
                    (x,r,c),(y,s,d) = refs
                    hist = Counter()
                    for a,b in product(x,y):
                        hist[a+b] += x[a]*y[b]
                    match(result['overall'][m], hist, r+s, c+d)
                    checked += 1
    return checked


if __name__ == '__main__':
    print('Independent histograms:', audit())
