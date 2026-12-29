"""Disconnected receipt reader. This file needs only Python 3.10+ and the pinned public inputs."""
from __future__ import annotations

from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE = HERE.parent / 'codex-135-rua-physical-action-tree'
OLD = HERE.parent / 'codex-142-rua-command-fidelity'
SCHEDULE = '83161793f20e773835283e1065d275747ee8ff35403e35c8dbd5980dace913be'
LEAVES = '7f4ecbf9d6d5e36b840647549bc64da3e8b1a2b2cd4809a1a68311d0860831d1'
LEGACY = '0deeea44b57c724784f252c9555aebdb30f1d20955fcf0247520a647b50bc786'
EARLY = {'q127': '59e047f1ee0ab6254a880b8d2b44f19f3849ab60b0cd436ecc7eeb7dc1d9b255',
         'q7': '47452c3b2169f39b721e99cc143cb0c08c8c0f2d079e7c7f31b3894c6b9cb8aa'}
PLAN = '7f529241615576bd20f492743e84fa0ab52f5de1e488289c69ff9f3eb1039784'
PILOT = 'a3b581e14ffe13792f8cb01b1785db27fb525172adc85f9ca5a2a59232f57d50'
CARD = '2833e23b12854c2f6b18e026edd2e5e66b147391d5553f67af2416f72bd8bb23'
REST = 'f23d88d3dedc04dcf2fbbbdc47352422eaa1479dc453bc7b6a9f02a0e3d65b1b'
LABELS = ('reference', 'frozen', 'feedback')


def require(value):
    if not value:
        raise ValueError('missing or inconsistent feedback evidence')


def encode(obj):
    return json.dumps(obj, sort_keys=True, allow_nan=False, separators=(',', ':')).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pin(doc):
    return digest(encode(doc))


def load(path, expected, *, canonical=False):
    raw = path.read_bytes()
    data = gzip.decompress(raw) if path.suffix == '.gz' else raw.replace(b'\r\n', b'\n')
    require(expected is not None and digest(data[:-1] if canonical else data) == expected)
    doc = json.loads(data)
    require(data == encode(doc) + b'\n')
    return doc


def events(proc, mask, target):
    term, coll = proc['terminal'], proc['collateral']
    maintained = term['goal_maintained']
    contacts = term['terminal_contact_steps']
    clear = target not in contacts
    gentle = coll['contact_ticks'] <= 2 and all(
        x['max_deg'] <= 10 + 1e-9 and x['max_mm'] <= 10 + 1e-9 for x in coll['by_body'].values())
    strict = maintained and not contacts
    tolerant = maintained and clear and gentle
    stable = proc['stable_grips'][target]
    require(term['horizon'] == 280 and type(maintained) is bool and clear is proc['targets_released']
            and gentle is coll['minimal_effect'] and strict is term['strict']
            and tolerant is proc['quality']['tolerant'] and type(term['other_run3']) is bool
            and term['grasp_first'] == (stable[0] if stable else None) and type(mask) is int and mask in range(4))
    return strict, tolerant, bool(stable), term['other_run3'], mask == 3


def extract():
    jobs = load(TREE / 'freeze.json', SCHEDULE)['jobs']
    leaves = load(TREE / 'leaves.json.gz', LEAVES)
    bulk = load(OLD / 'groups.json.gz', LEGACY)
    responses = {m: load(OLD / (m + '-pilot.json'), p) + sum(bulk[m], []) for m, p in EARLY.items()}
    plan = load(HERE / 'plan.json.gz', PLAN, canonical=True)['rows']
    data = []
    for name, stamp, subset in [('pilot', PILOT, plan[:8]), ('rest', REST, plan[8:])]:
        doc = load(HERE / (name + '.json.gz'), stamp, canonical=True)
        order = dict(phase=name, keys=[x['key'] for x in subset], plan=PLAN, pilot=None if name == 'pilot' else PILOT)
        require(doc['grant'] == pin(order) and len(doc['rows']) == len(subset))
        data.extend(doc['rows'])
    require(len(plan) == len(data) == 160 and len(jobs) == len(leaves) == 80)
    results, paired_returns = {}, {}
    for idx, (original, spec, fixed) in enumerate(zip((v for v in leaves for _ in range(2)), plan, data, strict=True)):
        i, mode = idx // 2, ('q127', 'q7')[idx % 2]
        route = ('ap', 'ar', 'bp', 'br')[i // 4 % 4]
        target = 'chocolate_pudding_1' if route[0] == 'a' else 'cream_cheese_1'
        job = jobs[i]
        require(job['init'] == i // 16 and job['route'] == route and job['fault'] == (i % 4 >= 2)
                and job['suffix'] == ('RETRACT', 'RETRY')[i % 2] and job['key'] == spec['branch']
                and original['physical']['key'] == job['key'])
        ref = original['physical']['outcomes'][route]
        reference = events(ref['process'], ref['target_mask'], target)
        live, frozen = responses[mode][i], fixed['physical']
        active, proof = live['physical'], spec['proof']
        require(pin(live) == spec['feedback'] and live['replay'] == pin(active)
                and proof['i'] == i and proof['mode'] == mode and frozen['requested'] == proof['requested']
                and frozen['applied'] == proof['applied'] and fixed['replay'] == pin(frozen)
                and fixed['key'] == spec['key'] == pin(dict(scene='living--chocolate_pudding--cream_cheese',
                    layout=i//16, ticks=280, applied=frozen['applied'])) and spec['key'] not in results)
        require(active['changed'] == frozen['changed'] == (list(range(221, 241)) if job['fault'] else []))
        prefix = [(p['prefixes']['240'], p['mask'], p['held'], p['openings'][2]) for p in (frozen, active)]
        require(paired_returns.setdefault((i // 2, mode), prefix) == prefix)
        arms = (reference, events(frozen['process'], frozen['mask'], target),
                events(active['process'], active['mask'], target))
        results[fixed['key']] = [''.join('1' if bit else '0' for bit in trio) for trio in zip(*arms, strict=True)]
    require(len(results) == 160 and len(paired_returns) == 80)
    return results


def check_counts(triples, report):
    hist = Counter(triples)
    require(report['n'] == len(triples) and len(triples) > 0 and
            report['patterns'] == {f'{j:03b}': hist[f'{j:03b}'] for j in range(8)})
    lost = sum(v.startswith('10') for v in triples)
    restored = sum(v == '101' for v in triples)
    require(report['counts'] == {k: sum(int(v[i]) for v in triples) for i, k in enumerate(LABELS)}
            and report['lost_when_frozen'] == lost and report['restored'] == restored
            and report['restoration_rate'] == (restored/lost if lost else None)
            and report['still_lost'] == lost - restored and report['lost_only_with_feedback'] == hist['110']
            and report['gained_only_with_feedback'] == hist['001']
            and report['feedback_vs_frozen'] == dict(gained=sum(v.endswith('01') for v in triples),
                                                   lost=sum(v.endswith('10') for v in triples)))


def verify():
    card = load(HERE / 'card.json', CARD, canonical=True)
    rows = extract()
    require(card['rows'] == pin(rows) and card['ordered_arms'] == list(LABELS) and card['plan'] == PLAN
            and card['pilot'] == PILOT and card['rest'] == REST and card['new_policy_calls'] == 0
            and [card[k] for k in ('new_frozen', 'reused_reference', 'reused_feedback')] == [160, 80, 160]
            and card['events'] == ['strict', 'tolerant', 'grasp', 'other_run3', 'held_at_return'])
    plan = load(HERE / 'plan.json.gz', PLAN, canonical=True)['rows']
    for part, begin, end in [('development', 0, 32), ('transfer', 32, 160)]:
        for n, mode in enumerate(EARLY):
            sample = list(rows.values())[begin+n:end:2]
            part_card = card[part][mode]
            require(16*part_card['layouts'] == len(sample) == 4*part_card['routes'])
            for i, name in enumerate(['strict', 'tolerant', 'grasp']):
                check_counts([v[i] for v in sample], part_card['events'][name])
            for offset, label in enumerate(('normal_retract', 'normal_retry', 'blocked_retract', 'blocked_retry')):
                check_counts([v[0] for v in sample[offset::4]], part_card['strict_by_path'][label])
            for i, arm in enumerate(LABELS):
                require(part_card['other_run3_events'][arm] == sum(int(v[3][i]) for v in sample))
                for name, start in [('normal', 0), ('blocked', 2)]:
                    require(part_card['held_at_240'][name][arm] == sum(int(v[4][i]) for v in sample[start::4]))
            for field in ('first_servo', 'first_wire'):
                require(part_card[field] == Counter(str(v['proof'][field]) for v in plan[begin+n:end:2]))
    return pin(card)


if __name__ == '__main__':
    print('Verified 160 fixed-skill comparisons, no agent trials:', verify())
