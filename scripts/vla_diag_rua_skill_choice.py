"""Create text-only, counterbalanced single-delegation questions. No exam labels or execution."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path

import vla_diag_rua_transfer as transfer
from vla_diag_rua_transfer import ROLES, digest, encode, need, parts, read, validate_plan

VERSION = 'rua-anonymous-skill-choice-v1'
HEADER = ('Choose one controller for a robot on a new table. The controller will execute the entire request. '
          'The two controllers are named A and B. The following records come from a different table. '
          'A success means the final placement was sustained without finger contact.')
FOOTER = 'Which controller is more likely to succeed? Answer with A or B only.'


def packet(text):
    return encode({'text':text})


def question(text):
    return sha256(packet(text)).hexdigest()


def prompt(totals, examples, query, swap):
    """Only text, source counts and two source bit pairs. No hidden label, task key or room."""
    need(type(swap) is int and swap in (0,1), 'binding')
    need(len(totals) == len(examples) == 2 and {parts(q)[1] for q, _, _ in examples} == set(totals)
         and len({parts(q)[0] for q, _, _ in examples}) == 1 and parts(query)[1] in totals, 'example shape')
    lines = [HEADER, 'Other objects: successes / attempts by destination']
    for dest, (n, a, b) in sorted(totals.items()):
        need(all(type(v) is int and 0 <= v <= n for v in (n,a,b)) and n > 0, 'bad source count')
        first, second = (b,a) if swap else (a,b)
        lines.append(f'{dest}: A {first}/{n}, B {second}/{n}')
    lines.append('Two example requests:')
    for text, a, b in examples:
        need(type(a) is type(b) is bool,'missing source outcome')
        first, second = (b,a) if swap else (a,b)
        tags = ('failed','succeeded')
        lines.append(f'{text}: A {tags[first]}, B {tags[second]}')
    lines += ['New request: '+query, FOOTER]
    return '\n'.join(lines)


def schedule(plan, pin, source):
    """Strict feedback at the first workspace of each pair only. One wire per distinct payload."""
    validate_plan(plan, pin)
    allowed = set().union(*(transfer.source_keys(r, 0) for r in plan['routes']))
    need(set(source) == allowed and all(type(v) is bool for v in source.values()), 'source-only feedback required')
    positions, texts, pilot = [], {}, set()
    for route in plan['routes']:
        groups = route['groups']

        def labels(i, j):
            return [source[k] for k in groups[i]['starts'][0]['keys'][j]]

        for i, g in enumerate(groups):
            totals = {}
            for group, row in transfer.background_indices(route, i):
                name = parts(groups[group]['prompts'][row])[1]
                count = totals.setdefault(name, [0,0,0])
                count[0] += 1
                for k, yes in enumerate(labels(group,row), 1):
                    count[k] += yes
            for j, query in enumerate(g['prompts']):
                same = [j//2*2, j//2*2+1]
                partner = [(q+2)%4 for q in same]
                cell = {}
                for role, words, outcomes in zip(ROLES,(partner,same,same),(partner,same,partner),strict=True):
                    examples = [[g['prompts'][q],*labels(i,r)] for q,r in zip(words,outcomes,strict=True)]
                    cell[role] = []
                    for swap in (0,1):
                        text = prompt(totals,examples,query,swap)
                        key = question(text)
                        need(texts.setdefault(key, text) == text, 'wire collision')
                        cell[role].append(key)
                        if i == j == 0:
                            pilot.add(key)
                positions.append(cell)
    manifest = dict(schema=VERSION, plan=pin, source=digest(source), positions=positions,
                    pilot=sorted(pilot), rest=sorted(set(texts)-pilot))
    return manifest, texts


def coverage(manifest):
    cases = manifest['positions']
    hits = Counter(k for row in cases for keys in row.values() for k in keys)
    schedule = manifest['pilot']+manifest['rest']
    need(set(schedule) == set(hits) and len(schedule) == len(hits) and
         all(set(m) == set(ROLES) and all(len(x) == 2 for x in m.values()) for m in cases), 'invalid roster')
    return dict(test_requests=len(cases), logical=sum(hits.values()), calls=len(hits),
                reuse=sum(hits.values())-len(hits), pilot=len(manifest['pilot']), rest=len(manifest['rest']),
                same_binding_payload={k:sum(m[k][0] == m[k][1] for m in cases) for k in ROLES},
                same_matched_misbound=sum(m['matched'] == m['misbound'] for m in cases))


def choices(manifest, replies):
    """Undo the symbol swap before any comparison. Requires exact full coverage."""
    n = coverage(manifest)
    order = manifest['pilot']+manifest['rest']
    need(set(replies) == set(order) and all(type(v) is str and v in ('A','B') for v in replies.values()),
         'missing, invalid or unexpected reply')
    rows = [{k:[int(replies[q] == 'B') ^ i for i,q in enumerate(keys)] for k,keys in m.items()}
            for m in manifest['positions']]
    return dict(schedule=digest(manifest), coverage=n, replies=digest(replies), choices=rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('plan',type=Path)
    ap.add_argument('--pin',required=True)
    ap.add_argument('--source',required=True,type=Path)
    ap.add_argument('--schedule',required=True)
    ap.add_argument('--out',type=Path, help='New directory: expose one plain payload per hash, never the mapping.')
    a = ap.parse_args()
    manifest, texts = schedule(read(a.plan),a.pin,read(a.source))
    need(digest(manifest) == a.schedule, 'wrong source fold or prompts')
    if a.out:
        a.out.mkdir()
        for k, text in sorted(texts.items()):
            with (a.out/(k+'.json')).open('xb') as f:
                f.write(packet(text)+b'\n')
    print(encode(coverage(manifest)).decode())


if __name__ == '__main__':
    main()
