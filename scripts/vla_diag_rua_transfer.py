"""A CPU-only, one-delegation transfer control. Never executes a robot or queries a VLA.

Only fit() and select() are the learner. Identifiers, test outcomes, and the choice of
which names to withhold belong to the experimenter. The paired outcomes are reused,
not fresh online episodes or proof of the skills' pretraining exposure.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import gzip
import json
from pathlib import Path
import re

VERSION = 'rua-name-transfer-v1'
ROLES = ('withheld', 'matched', 'misbound')
DIRECTIONS = ('forward', 'reverse')
FLAGS = ('strict', 'tolerant', 'first_pass', 'ever_strict', 'with_regrasp', 'with_light_contact', 'other_run3')


def need(condition, message):
    if not condition:
        raise ValueError(message)


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('ascii')


def digest(obj):
    return sha256(encode(obj)).hexdigest()


def valid(x):
    return type(x) is str and re.fullmatch('[0-9a-f]{64}', x) is not None


def parts(text):
    """Read only the literal Atlas prompt. No object dictionary or hidden slot IDs."""
    need(type(text) is str, 'text only')
    m = re.fullmatch(r'put the ([a-z]+(?: [a-z]+)*) (on the plate|in the basket|in the wooden tray)', text)
    need(m is not None and not re.search(' (?:in|on) the ', m[1]), 'not one unambiguous single request')
    return m[1], m[2]


def fit(background, examples):
    """Learn receiver defaults and an exception table from (utterance, left SR bit, right SR bit)."""
    margin, counts = Counter(), Counter()
    background_names, names, exceptions = set(), set(), {}
    for group, batch in enumerate((background, examples)):
        for text, left, right in batch:
            need(type(left) is bool and type(right) is bool, 'expected strict bits')
            name, dest = parts(text)
            if not group:
                margin[dest] += int(right) - int(left)
                background_names.add(name)
            else:
                need(name not in background_names, 'example in background')
                names.add(name)
                counts[dest] += 1
                if left != right:
                    exceptions[text] = int(right)
    need(len(names) == 1 and len(margin) == 2 and counts == {d: 1 for d in margin}, 'need two example destinations')
    return {d: int(m > 0) for d, m in margin.items()}, exceptions


def select(model, text):
    defaults, exceptions = model
    destination = parts(text)[1]
    need(destination in defaults, 'unknown destination')
    return exceptions.get(text, defaults[destination])


def validate_plan(plan, pin):
    need(digest(plan) == pin and set(plan) == {'schema', 'skills', 'routes', 'parent'} and
         plan['schema'] == VERSION and valid(plan['parent']), 'wrong transfer plan')
    skills = plan['skills']
    need(type(skills) is list and len(set(skills)) == len(skills) == 2 and all(valid(s) for s in skills),
         'two different policies required')
    rooms, observations, keys = set(), set(), set()
    need(type(plan['routes']) is list and plan['routes'], 'empty plan')
    for route in plan['routes']:
        need(set(route) == {'rooms', 'groups'} and type(route['rooms']) is list and len(route['rooms']) == 2,
             'wrong workspace pair')
        for room in route['rooms']:
            need(type(room) is str and room and room not in rooms, 'repeated workspace')
            rooms.add(room)
        need(type(route['groups']) is list and len(route['groups']) > 1, 'no background')
        pairs, receivers = set(), set()
        for g in route['groups']:
            need(set(g) == {'prompts', 'layout', 'starts'} and type(g['layout']) is int and 0 <= g['layout'] < 5
                 and type(g['prompts']) is list and len(g['prompts']) == 4 and type(g['starts']) is list
                 and len(g['starts']) == 2, 'incomplete quartet')
            labels = list(map(parts, g['prompts']))
            (a, p), (_, r), (b, _), _ = labels
            need(a != b and p == 'on the plate' and p != r and labels == [(a,p), (a,r), (b,p), (b,r)],
                 'unpaired destination or instruction')
            pair = tuple(sorted((a,b)))
            need(pair not in pairs, 'duplicate object pair')
            pairs.add(pair)
            receivers.add(r)
            for s in g['starts']:
                need(set(s) == {'input', 'keys'} and valid(s['input']) and s['input'] not in observations,
                     'duplicate start or missing input commitment')
                observations.add(s['input'])
                need(type(s['keys']) is list and len(s['keys']) == 4, 'missing query')
                for k in s['keys']:
                    need(type(k) is list and len(k) == 2 and all(valid(v) for v in k) and k[0] != k[1]
                         and keys.isdisjoint(k), 'missing, repeated or aliased alternative')
                    keys.update(k)
        need(len(receivers) == 1, 'changed destination vocabulary')
    return keys


def background_indices(route, index):
    groups = route['groups']
    held = {parts(q)[0] for q in groups[index]['prompts']}
    return [[i, j] for i, g in enumerate(groups) for j, q in enumerate(g['prompts']) if parts(q)[0] not in held]


def source_keys(route, side):
    return {key for g in route['groups'] for ks in g['starts'][side]['keys'] for key in ks}


def decide(route, side, labels):
    """This function cannot accept a complete ledger. Only one source room's strict bits."""
    need(type(side) is int and side in (0, 1) and set(labels) == source_keys(route, side)
         and all(type(v) is bool for v in labels.values()), 'missing or non-source labels')
    groups = route['groups']

    def sample(i, j):
        g = groups[i]
        return [g['prompts'][j], *(labels[k] for k in g['starts'][side]['keys'][j])]

    fits = []
    for i, g in enumerate(groups):
        background = [sample(*pos) for pos in background_indices(route, i)]
        decisions = {role: [] for role in ROLES}
        check = 0
        for j in (0, 2):
            prompts = g['prompts'][j:j+2]
            direct = [sample(i, j+r) for r in (0, 1)]
            other = [sample(i, 2-j+r) for r in (0, 1)]
            wrong = [[q, *row[1:]] for q, row in zip(prompts, other, strict=True)]
            for role, data in zip(ROLES, (other, direct, wrong), strict=True):
                model = fit(background, data)
                decisions[role].extend(select(model, q) for q in prompts)
                if role == 'matched':
                    for q, a, b in direct:
                        if a != b:
                            need(select(model, q) == int(b), 'source positive control failed')
                            check += 1
        fits.append(dict(background=digest(background), n=len(background), source_discordant=check, choices=decisions))
    return fits


def check_evidence(plan, pin, ledger, receipt):
    keys = validate_plan(plan, pin)
    need(digest(ledger) == receipt and set(ledger) == {'plan', 'outcomes'} and ledger['plan'] == pin and
         type(ledger['outcomes']) is dict and set(ledger['outcomes']) == keys, 'unbound, missing or extra outcome')
    for e in ledger['outcomes'].values():
        need(set(e) == {*FLAGS, 'strict20', 'calls', 'wall_ns', 'blocked_ns'} and all(type(e[k]) is bool for k in FLAGS)
             and (e['strict20'] is None or type(e['strict20']) is bool and e['ever_strict']) and
             (not e['strict'] or e['ever_strict']) and (not e['first_pass'] or e['strict'] and e['tolerant'])
             and (not (e['with_regrasp'] or e['with_light_contact']) or e['tolerant'] and not e['first_pass']),
             'contradictory event')
        need(all(type(e[k]) is int for k in ('calls','wall_ns','blocked_ns')) and 1 <= e['calls'] <= 280
             and 0 < e['blocked_ns'] <= e['wall_ns'], 'invalid nested clock')
    return ledger['outcomes']


def decisions(plan, pin, ledger, receipt):
    outcomes = check_evidence(plan, pin, ledger, receipt)
    out = dict(plan=pin, receipt=receipt, routes=[])
    for route in plan['routes']:
        results = {}
        for s, name in enumerate(DIRECTIONS):
            source = {k: outcomes[k]['strict'] for k in source_keys(route, s)}
            results[name] = decide(route, s, source)
        out['routes'].append(results)
    return out


def read(path):
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == '.gz' else raw)



def rate(bits):
    values = [v for v in bits if v is not None]
    return dict(yes=sum(values), n=len(values), rate=sum(values)/len(values) if values else None)


def summarize(rows, detail=True):
    """One row per test request, never one row per policy or alternative role."""
    need(rows, 'empty test split')
    possible = [a['strict'] or b['strict'] for _, (a,b), _ in rows]
    unique = [a['strict'] != b['strict'] for _, (a,b), _ in rows]
    out = dict(n=len(rows), both=sum(possible)-sum(unique), neither=len(rows)-sum(possible),
               one=sum(unique), strict_ceiling=rate(possible), policies={})
    reference = [pair[c['withheld']]['strict'] for _,pair,c in rows]
    for role in (*ROLES, 'left', 'right'):
        selected = [c[role] for _,_,c in rows]
        values = [pair[z] for z, (_,pair,_) in zip(selected, rows, strict=True)]
        strict = [e['strict'] for e in values]
        win = rate(v for v, only in zip(strict, unique, strict=True) if only)
        need(sum(strict) == out['both'] + win['yes'], 'inconsistent selection margin')
        change = Counter(zip(reference, strict, strict=True))
        moves = dict(switched=sum(c[role] != c['withheld'] for _,_,c in rows),
                     gain=change[False,True], loss=change[True,False],
                     retained=change[True,True], neither=change[False,False])
        item = dict(strict=rate(strict), hit_if_one=win, missed=win['n']-win['yes'],
                    right=sum(selected), vs_withheld=moves)
        if detail:
            coverage = defaultdict(bool)
            for (q, _, _), yes in zip(rows, strict, strict=True):
                coverage[q] |= yes
            item.update({k:rate(e[k] for e in values) for k in (*FLAGS[1:], 'strict20')},
                        lost_by_end=rate(not e['strict'] for e in values if e['ever_strict']),
                        meanings=rate(coverage.values()), sim_s=14*len(rows),
                        **{k:sum(e[k] for e in values) for k in ('calls','blocked_ns','wall_ns')})
        out['policies'][role] = item
    return out


def card(plan, pin, ledger, receipt, choices):
    need(encode(choices) == encode(decisions(plan, pin, ledger, receipt)), 'missing or changed delegation')
    report = dict(plan=pin, receipt=receipt, choices=digest(choices))
    for s, direction in enumerate(DIRECTIONS):
        rows, by_route = [], {}
        for route, assignments in zip(plan['routes'], choices['routes'], strict=True):
            cases = []
            for g, fold in zip(route['groups'], assignments[direction], strict=True):
                for j, q in enumerate(g['prompts']):
                    keys = g['starts'][1-s]['keys'][j]
                    values = [ledger['outcomes'][k] for k in keys]
                    picks = {role:fold['choices'][role][j] for role in ROLES}
                    cases.append((q, values, dict(picks, left=0, right=1)))
            by_route[route['rooms'][1-s]] = dict(test=summarize(cases), source=route['rooms'][s],
                source_discordant=sum(item['source_discordant'] for item in assignments[direction]),
                starts=len(route['groups']))
            rows.extend(cases)
        block = dict(total=summarize(rows), by_test_room=by_route)
        for k, name in enumerate(('by_target','by_receiver')):
            strata = defaultdict(list)
            for entry in rows:
                strata[parts(entry[0])[k]].append(entry)
            block[name] = {label:summarize(sub, False) for label, sub in sorted(strata.items())}
        report[direction] = block
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('plan', type=Path)
    ap.add_argument('--pin', required=True)
    ap.add_argument('--evidence', type=Path)
    ap.add_argument('--receipt')
    ap.add_argument('--choices', type=Path, help='Verify existing decisions before scoring. Omit to emit decisions only.')
    a = ap.parse_args()
    p = read(a.plan)
    keys = validate_plan(p, a.pin)
    if not a.evidence:
        need(a.choices is None and a.receipt is None, 'missing evidence')
        answer = dict(keys=len(keys), score=None)
    else:
        need(a.receipt is not None, 'missing trusted evidence pin')
        evidence = read(a.evidence)
        if a.choices is None:
            answer = decisions(p, a.pin, evidence, a.receipt)
        else:
            answer = card(p, a.pin, evidence, a.receipt, read(a.choices))
    print(encode(answer).decode('ascii'))


if __name__ == '__main__':
    main()
