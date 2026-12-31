"""Offline reader: no scene enumeration, simulator or model needed to verify closed phases."""
import argparse
from collections import Counter
from importlib.metadata import version
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PREV = HERE.parent/'codex-367-atlas-depth-alignment'
OTHER = HERE.parent/'codex-373-atlas-distractor-alignment'
ORDERED = HERE.parent/'codex-389-atlas-ordered-alignment'
sys.path[:0] = [str(ROOT/'scripts'), str(PREV), str(ORDERED)]
import vla_diag_atlas_reference_choice as task
import plan367 as parent
import read389 as ordered
from plan367 import STACK, VIEWS, encode, need, pin, read, save, sha256, valid

BASE = '862c58b1c0251abb4a28585b81af4d7616afd08d97f424ac15e3d470c54a0a46'
ARMS = ('toward-0', 'toward-1', 'idle')
RULE = 'fixed-mover-measured-reference-osc-v1'
PILOT = (0, 21, 42, 63)
PHASES = dict(pilot=PILOT, tail=tuple(i for i in range(len(task.STARTS)) if i not in PILOT))


def sha(data):
    return sha256(data).hexdigest()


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
    need(parent.locked() == BASE, 'base sources changed')
    groups = [group(i) for i in range(len(task.STARTS))]
    prev = [g for folder in (PREV, OTHER, ORDERED) for g in read(folder/'plan.json')['groups']]
    for k, count in dict(keys=192, requests=128, seed=64, graph=16).items():
        def values(rows):
            if k == 'graph':
                return {(w, *sorted(items)) for w,*items in (r[k].split('--') for r in rows)}
            return {v for row in rows for v in (row[k] if k in ('keys', 'requests') else [row[k]])}
        need(len(values(groups)) == count and not values(groups) & values(prev), 'duplicate '+k)
    paths = [Path(__file__), HERE/'run398.py', Path(task.__file__), Path(ordered.__file__),
             ROOT/'scripts/vla_diag_atlas_ordered_alignment.py', OTHER/'plan.json', ORDERED/'plan.json']
    return dict(version=task.VERSION, parent=BASE, rule=RULE, groups=groups, arms=list(ARMS),
                phases={k:list(v) for k,v in PHASES.items()}, horizon=task.TICKS, wall_ns=task.WALL_NS,
                hz=20, pixels=12, sources={p.relative_to(ROOT).as_posix():sha(p.read_bytes().replace(b'\r\n',b'\n'))
                                          for p in paths})


def lock():
    spec = plan()
    need(encode(spec) == encode(read(HERE/'plan.json')), 'manifest or source drift')
    return pin(spec)


def check_spec(job, spec):
    stem, table, kind, _ = task.atlas.ARENAS[job['room']]
    names = job['items']
    need(spec['problem_name'] == f'libero_{stem}_manipulation' and spec['fixtures'] == {kind:[table]} and
         spec['objects'] == {n:[n+'_1'] for n in names} and len(spec['regions']) == 5 and
         spec['obj_of_interest'] == [n+'_1' for n in names] and
         ' '.join(spec['language_instruction']) == job['instruction'] and
         spec['initial_state'] == [['on', n+'_1', table+'_slot_'+n] for n in names] and
         spec['goal_state'] == [job['atoms'][job['reference']]], 'native specification mismatch')
    for n, (x, y, w) in job['zones_mm'].items():
        cell = spec['regions'][table+'_'+n]
        need(cell['target'] == table and cell['ranges'] == [[(x-w)/1000, (y-w)/1000, (x+w)/1000, (y+w)/1000]],
             'incorrect region')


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


def screen(pair):
    reasons = ordered.screen(pair)
    if not task.valid_gaps(pair[0]['start']['gaps_um']) and 'gaps' not in reasons:
        reasons.append('gaps')
    return reasons


def recount_arm(record, key, start, arm):
    need(set(record) == {'key','motion','wall_ns','replay_ns','replayed'} and record['key'] == key and
         all(type(record[k]) is int and 0 < record[k] < task.WALL_NS for k in ('wall_ns','replay_ns')),
         'control key or budget')
    m = record['motion']
    need(set(m) == {'start','states','commands','raw','signals','sim_us','key'} and m['key'] == key and
         m['start'] == pin(start) and type(m['sim_us']) is int and m['sim_us'] == 14000000 and
         all(valid(m[k]) for k in ('commands','states','raw')) and record['replayed'] == pin(m) and
         (m['commands'] == sha(ordered.IDLE)) == (arm == 'idle'), 'replay or neutral mismatch')
    pair = [task.score(m['signals'], start['gaps_um'], j) for j in (0,1)]
    need(not all(x['strict'] for x in pair), 'both separated goals accepted')
    if arm == 'idle':
        need(not any(x['relation20'] or x['strict'] for x in pair) and not any(r[12] for r in m['signals']),
             'failed idle control')
    return pair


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
                status=dict(Counter(r['status'] for r in rows)), controls=sum(len(d['arms']) for d in docs),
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
