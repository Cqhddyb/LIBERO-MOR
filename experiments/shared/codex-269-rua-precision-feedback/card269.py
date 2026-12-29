"""Recount the exact three-way fixed-skill controls, with separate development and transfer panels."""
from __future__ import annotations

from collections import Counter
import gzip
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from plan269 import HERE, ARMS, controls, encode, locked, need, old, paired, pin, run, skill
from run269 import PLAN, order, validate
import independent269 as second

PILOT = 'a3b581e14ffe13792f8cb01b1785db27fb525172adc85f9ca5a2a59232f57d50'
EVENTS = ('strict', 'tolerant', 'grasp', 'other_run3', 'held_at_return')
NAMES = ('reference', 'frozen', 'feedback')


def read(phase, stamp):
    grant = order(phase, None if phase == 'pilot' else PILOT)
    raw = gzip.decompress((HERE / (phase + '.json.gz')).read_bytes())
    doc = json.loads(raw)
    need(raw == encode(doc) + b'\n' and pin(doc) == stamp and set(doc) == {'grant', 'rows'}
         and doc['grant'] == pin(grant) and [r['key'] for r in doc['rows']] == grant['keys'],
         'incomplete or substituted group')
    return doc['rows']


def matching(records):
    need(len(records) == 160, 'waiting for all frozen controls')
    aligned = {}
    prefixes = {}
    for k, item in enumerate(records):
        validate(k, item)
        i, m = k // 2, ARMS[k % 2]
        arms = run.original(i), item['physical'], controls()[m][i]['physical']
        for arm, p in enumerate(arms):
            for t in ('140', '220', '240'):
                key = m, arm, i//4, t, i % 4 >= 2 if t == '240' else None
                obs = [p['prefixes'][t]]
                if t == '240':
                    obs.extend([p['mask'], p['held'], p['openings'][2]])
                need(prefixes.setdefault(key, obs) == obs, 'a later choice changed an earlier observation')
        events = [old.events(i, p) for p in arms]
        aligned[item['key']] = [''.join(str(int(e[f])) for e in events) for f in EVENTS]
    need(len(prefixes) == 480 and len(aligned) == 160, 'missing comparison')
    return aligned


def split(bits, mode, indices):
    rows, _ = locked()
    by_id = {i: rows[i*2 + ARMS.index(mode)] for i in indices}

    def measure(ids, event):
        keys = [by_id[i]['key'] for i in ids]
        observed = {k: dict(zip(NAMES, (v == '1' for v in bits[k][EVENTS.index(event)]), strict=True))
                    for k in keys}
        return paired(keys, observed)

    def ticks(field):
        counts = Counter(row['proof'][field] for row in by_id.values())
        return {str(t): counts[t] for t in sorted(counts)}

    conditions = sorted({old.condition(i) for i in indices})
    return dict(layouts=len(set(i//16 for i in indices)), routes=len(indices)//4,
                events={e: measure(indices, e) for e in EVENTS[:3]},
                other_run3_events=measure(indices, 'other_run3')['counts'],
                held_at_240={name: measure([i for i in indices if i % 4 == off], 'held_at_return')['counts']
                             for off, name in ((0, 'normal'), (2, 'blocked'))},
                strict_by_path={name: measure([i for i in indices if old.condition(i) == name], 'strict')
                                for name in conditions},
                first_servo=ticks('first_servo'), first_wire=ticks('first_wire'))


def derive():
    matrix = matching(read('pilot', PILOT) + read('rest', second.REST))
    need(matrix == second.extract(), 'independent reader disagrees')
    sets = {}
    for name, ids in (('development', range(16)), ('transfer', range(16, 80))):
        sets[name] = {m: split(matrix, m, ids) for m in ARMS}
    return dict(plan=PLAN, pilot=PILOT, rest=second.REST, ordered_arms=list(NAMES), events=list(EVENTS),
                rows=pin(matrix), new_frozen=160, reused_reference=80, reused_feedback=160,
                new_policy_calls=0, **sets)


def verify():
    doc = derive()
    need(skill.raw(HERE / 'card.json') == encode(doc) + b'\n', 'published card changed')
    return doc


def display(doc):
    for title in ('development', 'transfer'):
        for m, row in doc[title].items():
            x = row['events']['strict']
            print('Fixed servo |', title, m, '| strict per', x['n'], x['counts'],
                  '| restored / lost when frozen:',
                  f"{x['restored']}/{x['lost_when_frozen']}" if x['lost_when_frozen'] else 'NA (no losses)',
                  '| loss only with feedback:', x['lost_only_with_feedback'])


if __name__ == '__main__':
    if sys.argv[1:] == ['--export']:
        skill.save(HERE / 'card.json', derive())
    else:
        need(not sys.argv[1:], 'unknown operation')
    doc = verify()
    display(doc)
    print(pin(doc))
