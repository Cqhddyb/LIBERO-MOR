"""Portable trusted-side evaluator. Use inside the verified ZIP (Python >= 3.10)."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import vla_diag_atlas_ordered_alignment as task
from vla_diag_atlas_ordered_alignment import need, atlas

SCHEMA = 'atlas-order-card-v1'
SIM_US = task.TICKS * 50000


def digest(x):
    return atlas.sha(atlas.canonical(x))


def valid(x):
    return type(x) is str and len(x) == 64 and all(c in '0123456789abcdef' for c in x)


def read(path):
    def unique(fields):
        data = dict(fields)
        need(len(fields) == len(data), 'duplicate JSON field')
        return data
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def load(pin):
    raw = (HERE/'catalog.json').read_bytes()
    need(sha256(raw).hexdigest() == pin, 'catalog differs from supplied digest')
    data = json.loads(raw)
    need(data['version'] == task.VERSION and valid(data['source']), 'invalid task catalog')
    ids = [s['index'] for s in data['starts']]
    need(ids and ids == sorted(set(ids)), 'invalid catalog order')
    for s in data['starts']:
        jobs = [task.generate(s['index'], j)[0] for j in (0,1)]
        need(s['seed'] == jobs[0]['seed'] and s['requests'] == [j['request'] for j in jobs]
             and task.valid_gaps(s['screen']['start']['gaps_um']), 'different task or measured gaps')
    return data


def binding(catalog, i, first):
    j, _ = task.generate(i, first)
    matches = [s for s in catalog['starts'] if s['index'] == i]
    need(len(matches) == 1, 'not a qualified pair')
    return dict(index=i, first=first, seed=j['seed'], request=j['request'], bddl=j['bddl'], hz=20,
                ticks=task.TICKS, screen=matches[0]['screen'], source=catalog['source'])


def export(catalog, i, first, dest):
    b = binding(catalog, i, first)
    job, text = task.generate(i, first)
    need(atlas.sha(text) == b['bddl'], 'BDDL mismatch')
    dest.mkdir(exist_ok=False)
    for name, value in [('instruction.txt', job['instruction']), ('generated.bddl', text),
                        ('binding.json', atlas.canonical(b)+'\n')]:
        with (dest/name).open('xb') as f:
            f.write(value.encode('utf8'))
    return dict(request=b['request'], instruction=job['instruction'])


def trial_key(b, actor):
    need(valid(actor), 'actor must commit to a fixed participant and settings')
    return digest([SCHEMA, b['request'], actor])


def record(b, actor, *, signals, sim_us, wall_ns, wait_ns):
    """Build a local record after execution. Do not use this as a pre-run reservation."""
    return dict(binding=b, actor=actor, key=trial_key(b, actor), signals=signals,
                sim_us=sim_us, wall_ns=wall_ns, wait_ns=wait_ns)


def judge(catalog, row):
    need(type(row) is dict and set(row) == {'binding','actor','key','signals','sim_us','wall_ns','wait_ns'},
         'wrong record schema')
    b = row['binding']
    expected = binding(catalog, b['index'], b['first'])
    need(atlas.canonical(b) == atlas.canonical(expected) and row['key'] == trial_key(b, row['actor']),
         'binding or identity mismatch')
    need(all(type(row[k]) is int for k in ('sim_us','wall_ns','wait_ns')) and row['sim_us'] == SIM_US and
         0 < row['wall_ns'] < task.WALL_NS and 0 <= row['wait_ns'] <= row['wall_ns'], 'invalid clocks')
    gaps = b['screen']['start']['gaps_um']
    own, other = [task.score(row['signals'], gaps, j) for j in (b['first'], 1-b['first'])]
    return dict(key=row['key'], request=b['request'], index=b['index'], first=b['first'],
                assigned=own, swapped_diagnostic_only=other, wall_ns=row['wall_ns'],
                wall_minus_sim_ns=row['wall_ns']-1000*SIM_US, wait_ns=row['wait_ns'], certified=False)


def panel(catalog, rows, actor):
    """Exactly two independently issued records per eligible start, either input order."""
    expected = [trial_key(binding(catalog, s['index'], j), actor) for s in catalog['starts'] for j in (0,1)]
    need(type(rows) is list and len(rows) == len(expected), 'incomplete or extra trials')
    cards = [judge(catalog, r) for r in rows]
    by_key = {x['key']:x for x in cards}
    need(len(by_key) == len(expected) and set(by_key) == set(expected), 'wrong actor, duplicate or missing key')
    ordered = [by_key[k] for k in expected]
    marks = [x['assigned'] for x in ordered]
    keys = ('nominal20','relation20','released20','ordered','premature','lost_first','strict','low_impact')
    counts = {k:sum(m[k] for m in marks) for k in keys}
    counts.update(released_not_strict=sum(m['released20'] and not m['strict'] for m in marks),
                  wrong_order_strict=sum(x['swapped_diagnostic_only']['strict'] for x in ordered))
    both = sum(a['strict'] and b['strict'] for a,b in zip(marks[::2], marks[1::2], strict=True))
    return dict(version=SCHEMA, actor=actor, source=catalog['source'], trials=len(ordered), counts=counts,
                pairs=len(marks)//2, both_strict=both, one_strict=counts['strict']-2*both,
                neither_strict=len(marks)//2-counts['strict']+both,
                physical_us_each=SIM_US, medians_ns={k:median(r[k] for r in ordered)
                                                   for k in ('wall_ns','wall_minus_sim_ns','wait_ns')},
                certified=False, cards=ordered)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--pin', required=True, help='Independent SHA-256 of catalog.json including final LF')
    cmd = cli.add_subparsers(dest='op', required=True)
    cmd.add_parser('list')
    cmd.add_parser('example')
    task_cmd = cmd.add_parser('export')
    task_cmd.add_argument('index', type=int)
    task_cmd.add_argument('first', type=int, choices=(0,1))
    task_cmd.add_argument('directory', type=Path)
    cmd.add_parser('judge').add_argument('record', type=Path)
    full = cmd.add_parser('panel')
    full.add_argument('records', type=Path)
    full.add_argument('--actor', required=True)
    opt = cli.parse_args()
    cat = load(opt.pin)
    if opt.op == 'list':
        out = dict(indices=[s['index'] for s in cat['starts']], requests=2*len(cat['starts']))
    elif opt.op == 'example':
        demo = read(HERE/'example.json')
        need(digest(demo) == cat['example'], 'example drift')
        out = dict(kind='two privileged controls, not a participant', cards=[judge(cat,r) for r in demo])
    elif opt.op == 'export':
        out = export(cat, opt.index, opt.first, opt.directory)
    elif opt.op == 'panel':
        out = panel(cat, read(opt.records), opt.actor)
    else:
        out = judge(cat, read(opt.record))
    print(json.dumps(out, indent=2, ensure_ascii=True, allow_nan=False))


if __name__ == '__main__':
    main()
