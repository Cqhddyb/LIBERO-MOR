"""Rebuild each hardware stratum and compare the same instructions across Atlas workspaces."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys

from gate110 import HERE, bank, base, encode, need, read, save, sha
from resume110 import ALTERNATE, FIRST, check_row, dispatch, split
import vla_diag_atlas_panel as panel
sys.path.insert(0, str(HERE.parent/'codex-103-atlas-tbd-actuation-world'))
import audit as events

ARCHIVE = 'd04a1b930b3fdfce0635bdec5faa3c291889cf2ac10bc9d5213c27f66b135b3e'


PROFILES = {
    'reference': '3eaf19a0626654b8828d4c24053db78e64c9e639edb8b5259f2c5afe10c0d181',
    'alternate': '6f821188b9040c96da5a93ddc4361d983d0bb4b205f99affe7e3f2c8c8d166b2',
}
LIVING = '24eb6dfa8c20bce3c0946788281c3f4ed8b52eedb51350dd7b01b210c25163c6'


def check_bindings(proof):
    need(read(HERE/'living_equivalence.json', LIVING) == [sha(encode(r)) for r in proof['rows'][10:15]],
         'five independent living-room proofs do not match')
    need(validate_profile(read(base.HERE/'tbd_native_gate.json')) == PROFILES['reference'], 'original policy drift')


def inherited(plan, proof):
    old = read(base.HERE/'native_table.json', ARCHIVE)
    need(base.recover(b''.join(encode(r)+b'\n' for r in old['rows'])) == old, 'source rows changed')
    archived = {r['key']: r for r in old['rows'] if r['condition'] == 'clean'}
    rows = {k: archived[plan['jobs'][k]['key']] for k in proof['reused_slots']}
    rows[0] = read(HERE/'first.json', FIRST)
    return rows


def roster(plan, proof):
    items = []
    for j in plan['jobs']:
        pair = proof['rows'][j['slot']//4]
        items.append(base.breadth.item(j['scene'], j['init'], j['goal'], pair['cpu'][0]['end']))
    result = dict(schema=base.breadth.VERSION, layer='atlas-workspaces-110', budget=plan['budget'], items=items)
    pin = base.breadth.digest(result)
    need(len(base.breadth.index(result, pin)) == 80, 'incomplete task roster')
    return result, pin


def validate_profile(doc):
    need(encode(base.gate.report(doc['rows'], base.gate.NATIVE)) == encode(doc), 'invalid policy profile')
    return sha(encode(doc))


def validated(plan, proof, layer, doc):
    slots = split(plan, proof)[layer]
    need(set(doc) == {'profile', 'rows', 'metadata'} and len(doc['rows']) == len(slots), 'incomplete layer')
    profile = validate_profile(doc['profile'])
    need(profile == PROFILES[layer], 'wrong device response binding')
    result = {}
    for i, row, meta in zip(slots, doc['rows'], doc['metadata'], strict=True):
        need(type(meta.get('exclusive_at_end')) is bool and
             meta == dict(slot=i, layer=layer, profile=profile, exclusive_at_end=meta['exclusive_at_end']),
             'misassigned layer')
        check_row(plan, proof, i, row)
        result[i] = row
    return result


def contexts(cells):
    """Same semantic task and wording; never equate a tray with a basket or fill in missing rooms."""
    by_instruction = defaultdict(dict)
    for c in cells:
        key = c['object'], c['destination']
        room = c['workspace']
        need(room not in by_instruction[key] and type(c['strict']) is bool, 'missing or repeated room outcome')
        by_instruction[key][room] = c
    counts = {}
    for target in bank.TARGETS:
        for receiver in ('plate', 'basket', 'wooden_tray'):
            expected = {room for room, spec in bank.ARENAS.items() if receiver in ('plate', spec[-1])}
            group = by_instruction[target, receiver]
            need(set(group) == expected and len({r['semantic'] for r in group.values()}) == 1 and
                 len({r['instruction'] for r in group.values()}) == 1, 'unequal meaning or incomplete room coverage')
            counts[target, receiver] = (len(group), sum(r['strict'] for r in group.values()))
    need(len(by_instruction) == len(counts) == 30, 'extra semantic task')
    result = {}
    for destination in ('plate', 'basket', 'wooden_tray'):
        selected = {k[0]: v for k, v in counts.items() if k[1] == destination}
        result[destination] = dict(any_room=panel.rate([s > 0 for n, s in selected.values()]),
                                   every_room=panel.rate([s == n for n, s in selected.values()]),
                                   varies=panel.rate([0 < s < n for n, s in selected.values()]),
                                   by_object={t: dict(rooms=n, strict=s) for t, (n, s) in selected.items()})
    result['semantic_tasks'] = len(counts)
    result['any_room'] = panel.rate([s > 0 for n, s in counts.values()])
    result['every_room'] = panel.rate([s == n for n, s in counts.values()])
    return result


def process(rows):
    metrics = [events.outcome(row) for row in rows]
    return dict(episodes=len(rows), **{k: panel.rate([m[k] for m in metrics]) for k in panel.EVENTS},
                relaxed=panel.rate([m['relaxed'] for m in metrics]),
                with_regrasp=panel.rate([m['with_regrasp'] for m in metrics]),
                with_extra_close=panel.rate([m['with_extra_close'] for m in metrics]))


def combine(plan, proof, rows, sources):
    tasks, pin = roster(plan, proof)
    need(set(rows) == set(sources) and set(rows) <= set(range(80)), 'bad slot assignment')
    cells, envelopes = [], []
    for i in sorted(rows):
        row, item = rows[i], tasks['items'][i]
        need(row['key'] == plan['jobs'][i]['key'], 'misaligned job')
        base.clock(row['online'], plan['horizon'])
        scene = bank.SCENES[item['scene_id']]
        obj, dest = scene.assignments(item['goal'])[0]
        event = events.outcome(row)
        cells.append(dict(slot=i, layer=sources[i], workspace=scene.arena, scene_id=scene.id, init=item['init'],
                          object=obj, destination=dest, semantic=item['semantic'],
                          instruction=scene.detail(item['goal'])['instruction'], **{k: event[k] for k in panel.EVENTS}))
        envelopes.append(dict(request_id=item['request_id'], handover=item['handover'], result=row))
    data = dict(plan_sha256=pin, identity=plan['identity'], rows=envelopes)
    check = base.breadth.score(tasks, pin, data, revision_identity_sha256=base.IDENTITY)
    layers = {}
    for key in sorted(set(sources.values())):
        sub = [rows[i] for i in sorted(rows) if sources[i] == key]
        layers[key] = dict(cost=events.costs(sub), process=process(sub))
    report = dict(roster=pin, measured=len(rows), expected=80, complete=check['complete'],
                  pending=sorted(set(range(80))-set(rows)), layers=layers, cells=cells, scores=None)
    if check['complete']:
        def by(field):
            return {value: process([rows[c['slot']] for c in cells if c[field] == value])
                    for value in sorted({x[field] for x in cells})}
        breadth = check['scores']
        need(breadth['tasks'] == 80 and breadth['group_macro']['semantic']['groups'] == 30, 'wrong task count')
        report['scores'] = dict(process=process(list(rows.values())), by_workspace=by('workspace'),
                                by_destination=by('destination'), by_object=by('object'), context=contexts(cells),
                                strict_macro=breadth['group_macro'], scene_tasks=breadth['tasks'],
                                cost_new=events.costs([rows[i] for i in proof['new_slots']]))
    return report


def summary(docs):
    plan, proof = dispatch()
    check_bindings(proof)
    rows = inherited(plan, proof)
    sources = {k: ('shared_first' if k == 0 else 'AT08s') for k in rows}
    registered = split(plan, proof)
    need(set(docs) <= set(registered), 'unknown layer')
    for layer, doc in docs.items():
        checked = validated(plan, proof, layer, doc)
        need(rows.keys().isdisjoint(checked), 'duplicate key')
        rows.update(checked)
        for i, meta in zip(registered[layer], doc['metadata'], strict=True):
            sources[i] = layer if meta['exclusive_at_end'] else layer+'_shared'
    card = combine(plan, proof, rows, sources)
    card.update(schedule=proof['plan'], alternate=ALTERNATE, layer_digests={k: sha(encode(v)) for k, v in docs.items()},
                hardware_profiles={k: validate_profile(v['profile']) for k, v in docs.items()},
                new_requests=sum(not plan['jobs'][i]['reuse'] for i in rows), reused=len(proof['reused_slots']))
    return card


def export(layer, source):
    slots = split(*dispatch())[layer]
    doc = dict(profile=read(source/'synthetic.json'), rows=[read(source/f'{i:02d}.json') for i in slots],
               metadata=[read(source/f'{i:02d}.layer.json') for i in slots])
    validated(*dispatch(), layer, doc)
    raw = encode(doc)+b'\n'
    need(not any(x in raw for x in (b'/home/', b'/data/', b'http:', b'https:', b'GPU-', b'\\')), 'private data')
    with (HERE/(layer+'.json.gz')).open('xb') as f:
        f.write(gzip.compress(raw, mtime=0))


def check(write=False):
    docs = {}
    for layer in ('reference', 'alternate'):
        p = HERE/(layer+'.json.gz')
        if p.exists():
            raw = gzip.decompress(p.read_bytes())
            docs[layer] = json.loads(raw)
            need(raw == encode(docs[layer])+b'\n', 'noncanonical layer')
    result = summary(docs)
    if write:
        need(result['complete'], 'not all registered rows are available')
        save(HERE/'card.json', result)
    if (HERE/'card.json').exists():
        need(encode(result) == encode(read(HERE/'card.json')), 'published card drift')
    elif result['complete']:
        raise ValueError('missing final card')
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--export', choices=('reference', 'alternate'))
    p.add_argument('--from-dir', type=Path)
    p.add_argument('--write', action='store_true')
    a = p.parse_args()
    if a.export:
        export(a.export, a.from_dir)
    card = check(a.write)
    print('Atlas | measured', card['measured'], '/ 80 | new', card['new_requests'], '| reused', card['reused'])
    if not card['complete']:
        print('No total: outstanding slots', card['pending'])
        raise SystemExit(2)
    for k, m in {'all': card['scores']['process'], **card['scores']['by_workspace']}.items():
        print(k, ' | '.join(f"{name} {m[name]['n']}/{m[name]['d']}" for name in
                            ('grasp', 'ever_strict', 'strict', 'tolerant', 'first_pass', 'endpoint_loss_if_reached')))
