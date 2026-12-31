"""Offline reader: no scene enumeration, simulator or model needed to verify closed phases."""
import argparse
from collections import Counter
from importlib.metadata import version
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PARENT = HERE.parent/'codex-398-atlas-reference-choice'
sys.path.insert(0, str(PARENT))
import read398 as narrow
from read398 import (STACK, encode, need, pin, read, save, sha, ARMS, RULE, PILOT, PHASES, parent,
                     check_spec, screen, recount_arm)
import vla_diag_atlas_reference_clearance as task

BASE = '5d530ac75f957ad269ccb272e0d24d88231e5587cfdfa73b8ac63f33728ba84d'
FIRST = 'ee783b458648123b05138b982d626836936d4e929faba78e4cedd1f0ee8d5e7c'


def group(i):
    a, x = task.generate(i, 0)
    b, y = task.generate(i, 1)
    items = a['items']
    edit = x.replace(a['instruction'], b['instruction']).replace(' '.join(a['atoms'][0]), ' '.join(b['atoms'][1]))
    need(len(set(items)) == 3 and a['semantic'] == [items[2], items[0]] and b['semantic'] == [items[2], items[1]]
         and a['instruction'].replace(task.atlas.label(items[0]), task.atlas.label(items[1])) == b['instruction']
         and x != y and edit == y and all(a[k] == b[k] for k in ('seed', 'graph', 'zones_mm', 'atoms', 'items')),
         'mismatched reference pair')
    requests = [a['request'], b['request']]
    return dict(index=i, seed=a['seed'], graph=a['graph'], requests=requests,
                keys=[pin([task.VERSION, RULE, requests, arm]) for arm in ARMS])


def plan():
    need(narrow.lock() == BASE and pin(read(PARENT/'pilot.json.gz')) == FIRST, 'changed baseline')
    groups = [group(i) for i in range(len(task.STARTS))]
    prev = read(PARENT/'plan.json')['groups']
    for k in ('graph','seed','index'):
        need([r[k] for r in groups] == [r[k] for r in prev], 'not the declared matched layout')
    for k,n in [('requests',128),('keys',192)]:
        ids = {q for r in groups for q in r[k]}
        need(len(ids) == n and not ids.intersection(q for r in prev for q in r[k]), 'repeated '+k)
    paths = [Path(__file__), HERE/'run400.py', Path(task.__file__)]
    return dict(version=task.VERSION, parent=BASE, control=FIRST, rule=RULE, groups=groups, arms=list(ARMS),
                phases={k:list(v) for k,v in PHASES.items()}, horizon=task.TICKS, wall_ns=task.WALL_NS,
                hz=20, pixels=12, sources={p.relative_to(ROOT).as_posix():sha(p.read_bytes().replace(b'\r\n',b'\n'))
                                          for p in paths})


def lock():
    spec = plan()
    need(encode(spec) == encode(read(HERE/'plan.json')), 'manifest or source drift')
    return pin(spec)


def syntax():
    from runpy import run_path
    from tempfile import TemporaryDirectory
    need(all(version(k) == v for k,v in STACK.items()), 'native stack drift')
    parse = run_path(str(parent.PARSER))['robosuite_parse_problem']
    marks, meanings = set(), set()
    with TemporaryDirectory() as folder:
        for i in range(len(task.STARTS)):
            group(i)
            for j in (0, 1):
                job, text = task.generate(i, j)
                path = Path(folder)/(job['bddl']+'.bddl')
                with path.open('xb') as dst:
                    dst.write(text.encode())
                check_spec(job, parse(str(path)))
                marks.add(job['bddl'])
                meanings.add(tuple(job['semantic']))
    need(len(marks) == 128 and len(meanings) == 8 and
         not {'libero', 'mujoco', 'robosuite', 'torch'} & set(sys.modules), 'duplicate or unexpected import')
    print('syntax', len(marks), len(meanings), pin(sorted(marks)))


def assess(doc, i, seal):
    g = group(i)
    need(set(doc) == {'plan','index','screens','arms'} and doc['plan'] == seal and type(doc['index']) is int
         and doc['index'] == i, 'reset or plan mismatch')
    excluded = screen(doc['screens'])
    need(type(doc['arms']) is list and len(doc['arms']) == (0 if excluded else len(ARMS)), 'partial or extra attempts')
    scores = [recount_arm(r, g['keys'][j], doc['screens'][0]['start'], ARMS[j]) for j,r in enumerate(doc['arms'])]
    own = [scores[j][j] for j in (0,1)] if scores else []
    wrong = [scores[j][1-j] for j in (0,1)] if scores else []
    if scores:
        need(len({r['motion']['commands'] for r in doc['arms']}) == 3, 'duplicate control')
    status = ('excluded' if excluded else 'ambiguous' if any(x['strict'] for x in wrong) else
              'paired' if all(x['strict'] for x in own) else 'one-sided' if any(x['strict'] for x in own) else 'neither')
    return dict(index=i, graph=g['graph'], status=status, excluded=excluded, own=own, swapped=wrong,
                idle=scores[2] if scores else [], pixels=doc['screens'][0]['pixels'], evidence=pin(scores))


def compare(docs, rows):
    """The other 60 designs have no issued narrow control: never extrapolate the pairing."""
    prior = narrow.verify('pilot')
    old = {d['index']:d for d in prior['records']}
    matched = []
    def exposure(item):
        return [dict(strict=a['strict'], contact_ticks=a['other_ticks'], peak_um2=a['protected_um2'],
                     first_touch=a['first_touch'], first_mask=a['first_mask']) for a in item['own']]
    for doc,row in zip(docs,rows,strict=True):
        i = row['index']
        if i not in old:
            continue
        previous = narrow.assess(old[i], i, BASE)
        a,b = (d['screens'][0]['start'] for d in (old[i],doc))
        need(a['reset'] != b['reset'], 'same reset after changed geometry')
        matched.append(dict(index=i, nominal_increment_um=75000,
                            lateral_increment_um=[abs(y)-abs(x) for x,y in zip(a['sides_um'],b['sides_um'])],
                            depth_delta_um=[y-x for x,y in zip(a['gaps_um'],b['gaps_um'])],
                            narrow=exposure(previous), wide=exposure(row)))
    return matched


def summary(docs, ids, seal):
    need(type(docs) is list and len(docs) == len(ids) == len(set(ids)), 'partial roster')
    rows = [assess(d, i, seal) for d,i in zip(docs, ids, strict=True)]
    need(len({d['screens'][0]['start']['reset'] for d in docs}) == len(ids), 'repeated reset history')
    eligible = [r['index'] for r in rows if r['status'] == 'paired']
    def counts(kind):
        readings = [x for r in rows for x in r[kind]]
        return {k:sum(x[k] for x in readings) for k in
                ('relation20','nominal20','released20','ever_lost','lost_at_end','low_impact','strict')}
    jobs = [task.generate(i,j)[0] for i in eligible for j in (0,1)]
    return dict(plan=seal, records=pin(docs), judgments=pin(rows), eligible=eligible, designs=len(rows),
                matched=compare(docs,rows), status=dict(Counter(r['status'] for r in rows)), controls=sum(len(d['arms']) for d in docs),
                own=counts('own'), swapped=counts('swapped'), qualified_requests=len(jobs),
                graphs=len({j['graph'] for j in jobs}), directed_meanings=len({tuple(j['semantic']) for j in jobs}),
                any_reference_inflation=sum(a['strict'] and not b['strict'] for r in rows
                                            for a,b in zip(r['own'], r['swapped'], strict=True)),
                excluded_reasons=dict(Counter(k for r in rows for k in r['excluded'])), policy_runs=0)


def verify(phase):
    doc = read(HERE/(phase+'.json.gz'))
    need(set(doc) == {'records','summary'} and encode(doc['summary']) ==
         encode(summary(doc['records'], PHASES[phase], lock())), 'ledger or judge drift')
    return doc


def permit(phase):
    parent_pin = None
    if phase == 'tail':
        pilot = verify('pilot')
        need(pilot['summary']['eligible'] and not pilot['summary']['swapped']['strict'], 'ineligible pilot')
        parent_pin = pin(pilot)
    return dict(plan=lock(), phase=phase, pilot=parent_pin, groups=[group(i) for i in PHASES[phase]])


def collect():
    docs = [r for phase in PHASES for r in verify(phase)['records']]
    rows = sorted(docs, key=lambda r:r['index'])
    return rows, summary(rows, list(range(len(task.STARTS))), lock())


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--syntax', action='store_true')
    mode.add_argument('--freeze', action='store_true')
    mode.add_argument('--release', choices=PHASES)
    mode.add_argument('--verify', choices=PHASES)
    mode.add_argument('--collect', action='store_true')
    opt = cli.parse_args()
    if opt.syntax:
        syntax()
    elif opt.release:
        need(not (HERE/(opt.release+'.json.gz')).exists() and not (HERE/'tail.json.gz').exists(), 'closed')
        order = permit(opt.release)
        save(HERE/(opt.release+'.release.json'), order)
        print('release', pin(order))
    elif opt.verify:
        doc = verify(opt.verify)
        print(pin(doc), doc['summary'])
    elif opt.collect:
        _, stats = collect()
        print(pin(stats), stats)
    else:
        if opt.freeze:
            save(HERE/'plan.json', plan())
        print('plan', lock())
