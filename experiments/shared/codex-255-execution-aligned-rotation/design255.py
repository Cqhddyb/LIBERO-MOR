"""Compare recorded 152 sampling with one prospective deployment-aligned schedule."""
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / 'codex-152-target-rotation'), str(HERE.parents[2] / 'scripts')]
import protocol152 as p
import receipts152 as previous
from protocol152 import require, digest, read, encode
import vla_diag_execution_coverage as audit

PARENT = '8d9907914dbb9bdd2dca181a5faa73cc253d1f10a6fbf6b9cb2074dd68958050'
EVENTS = {'close':65, 'release':187}


def manifest():
    rows = {}
    for h in range(3):
        for item in p.spec(h)['samples']:
            key = p.corpus.directory(tuple(item['key']))
            pin = item['files']['action']
            require(rows.setdefault(key, pin) == pin, 'action identity differs across roles')
    require(len(rows) == 120, 'training partition')
    return rows


def action_proof(doc):
    wanted = [[k, v, list(EVENTS.values())] for k, v in sorted(manifest().items())]
    require(encode(doc) == encode(dict(files=120, ticks=28200, transitions=240, binding=digest(wanted))),
            'unknown command provenance or switch time')
    return digest(doc)


def grouped(stream):
    by_id = defaultdict(list)
    for index, t in stream:
        require(type(index) is int and type(t) is int, 'index type')
        by_id[index].append(t)
    require(set(by_id) == set(range(80)) and all(len(x) == len(set(x)) == 60 for x in by_id.values()),
            'incomplete schedule')
    return by_id


def positions(h):
    old = p.positions(h)
    table = {i:iter(audit.align(235, 10, row)) for i, row in grouped(old).items()}
    new = [[i, next(table[i])] for i, _ in old]
    require(len(new) == 4800 and all({*range(0, 235, 10)} <= set(row) for row in grouped(new).values()),
            'decision grid')
    keys = p.pool.selected(h)
    for j in range(0, len(new), 4):
        block = new[j:j+4]
        require(len({t for i, t in block}) == 1 and
                Counter((p.corpus.target_id(keys[i]), keys[i][2]) for i, _ in block) ==
                {(k, layout):1 for k in range(3) if k != h for layout in p.LAYOUTS}, 'quartet')
    return new


def records(h, new):
    keys = p.pool.selected(h)
    times = grouped(positions(h) if new else p.positions(h))
    return [dict(id=p.corpus.directory(key), length=235, execute=10, chunk=50, offsets=times[i],
                 events=EVENTS, supervised=10 if new else 50) for i, key in enumerate(keys)]


def recount(raw):
    proof = action_proof(raw)
    history = read(p.HERE/'training.json')
    require(digest(history) == PARENT, 'unverified earlier schedules')
    previous.verify(history)
    arms = []
    for h in range(3):
        old, new = p.positions(h), positions(h)
        require(history[h]['schedule'] == digest(old), 'historic positions')
        item = dict(held=p.DEV[h], controls=p.controls(h), inputs=p.ARM_PINS[h],
                    observed_schedule=digest(old), planned_schedule=digest(new),
                    replaced=sum(a != b for a, b in zip(old, new, strict=True)))
        for aligned, name in [(False, 'observed'), (True, 'planned')]:
            rows = records(h, aligned)
            item[name] = audit.report(rows, pin=digest(rows))
        arms.append(item)
    require(len({digest([t for _, t in positions(h)]) for h in range(3)}) == 1, 'unmatched temporal offsets')
    return dict(schema='execution-aligned-rotation-design-v1', parent=PARENT, commands=proof,
                unique_demos=120, unique_source_starts=60, seed=p.SEED, arms=arms,
                planned_updates_per_arm=300, score=None)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write', action='store_true')
    ap.add_argument('--export', type=Path)
    args = ap.parse_args()
    doc = recount(read(HERE/'commands.json'))
    if args.write:
        p.write(HERE/'design.json', doc)
    require(encode(doc) == encode(read(HERE/'design.json')), 'coverage differs')
    print('design', digest(doc))
    if args.export:
        args.export.mkdir()
    for h, item in enumerate(doc['arms']):
        print(item['held'], item['replaced'], item['planned_schedule'])
        for key in ('observed', 'planned'):
            print(key, item[key])
            if args.export:
                p.write(args.export/f'{key}{h}.json', records(h, key == 'planned'))
