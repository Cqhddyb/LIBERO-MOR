"""Offline reader: no scene enumeration, simulator or model needed to verify closed phases."""
import argparse
from collections import Counter
from importlib.metadata import version
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PREV = HERE.parent/'codex-367-atlas-depth-alignment'
OTHER = HERE.parent/'codex-373-atlas-distractor-alignment'
sys.path[:0] = [str(ROOT/'scripts'), str(PREV)]
import vla_diag_atlas_ordered_alignment as task
import plan367 as parent
from plan367 import STACK, VIEWS, encode, need, pin, read, save, sha256, valid

BASE = '862c58b1c0251abb4a28585b81af4d7616afd08d97f424ac15e3d470c54a0a46'
ARMS = ('ab', 'ba', 'a-only', 'idle')
RULE = 'measured-c-osc-sequence-v1'
PILOT = (0, 31)
PHASES = dict(pilot=PILOT, tail=tuple(i for i in range(32) if i not in PILOT))
IDLE = struct.pack('<7f', 0, 0, 0, 0, 0, 0, -1)*task.slide.TICKS


def sha(data):
    return sha256(data).hexdigest()


def group(i):
    a, x = task.generate(i, 0)
    b, y = task.generate(i, 1)
    need(a['semantic'] == [b['semantic'][1], b['semantic'][0], b['semantic'][2]] and
         len(set(a['items'])) == 3 and x != y and x.replace(a['instruction'], b['instruction']) == y and
         all(a[k] == b[k] for k in ('seed', 'graph', 'zones_mm', 'atoms', 'items')), 'not a language-only pair')
    requests = [a['request'], b['request']]
    return dict(index=i, seed=a['seed'], graph=a['graph'], requests=requests,
                keys=[pin([task.VERSION, RULE, requests, arm]) for arm in ARMS])


def plan():
    need(parent.locked() == BASE, 'base sources changed')
    groups = [group(i) for i in range(len(task.STARTS))]
    prev = read(PREV/'plan.json')['groups'] + read(OTHER/'plan.json')['groups']
    for k, count in dict(keys=128, requests=64, seed=32, graph=8).items():
        def values(rows):
            return {v for row in rows for v in (row[k] if k in ('keys', 'requests') else [row[k]])}
        need(len(values(groups)) == count and not values(groups) & values(prev), 'duplicate '+k)
    paths = [Path(__file__), HERE/'run389.py', Path(task.__file__)]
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
         spec['goal_state'] == job['atoms'], 'native specification mismatch')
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
    need(len(marks) == 64 and len(meanings) == 4 and
         not {'libero', 'mujoco', 'robosuite', 'torch'} & set(sys.modules), 'duplicate or unexpected import')
    print('syntax', len(marks), len(meanings), pin(sorted(marks)))


def screen(pair):
    need(type(pair) is list and len(pair) == 2, 'two independent screens required')
    for entry in pair:
        need(set(entry) == {'start', 'mask', 'pixels', 'rgb'} and valid(entry['mask']) and
             set(entry['rgb']) == set(VIEWS) and len(set(entry['rgb'].values())) == 2 and
             all(valid(v) for v in entry['rgb'].values()) and type(entry['pixels']) is list and
             len(entry['pixels']) == 3 and all(type(n) is int and n >= 0 for n in entry['pixels']) and
             sum(entry['pixels']) <= 256**2, 'invalid camera evidence')
        s = entry['start']
        need(set(s) == {'reset','end','gaps_um','sides_um','surface','contact','initial_zone','shift_um','angle_mdeg'}
             and valid(s['reset']) and valid(s['end']) and
             all(type(s[k]) is bool for k in ('surface', 'contact', 'initial_zone')) and
             all(type(s[k]) is int and 0 <= s[k] <= 10000000 for k in ('shift_um','angle_mdeg')) and
             all(type(s[k]) is list and len(s[k]) == 2 and all(type(n) is int and abs(n) <= 10000000 for n in s[k])
                 for k in ('gaps_um','sides_um')), 'invalid physical screen')
    a, b = pair
    need(all(encode(a[k]) == encode(b[k]) for k in ('start','mask','pixels')), 'unmatched physical reset or mask')
    reasons = ['unequal_'+k for k in VIEWS if a['rgb'][k] != b['rgb'][k]]
    left, right = s['sides_um']
    return reasons + [k for k, ok in (
        ('support', s['surface']), ('contact', not s['contact']), ('nominal', not s['initial_zone']),
        ('shift', s['shift_um'] <= 5000), ('rotation', s['angle_mdeg'] <= 5000),
        ('gaps', task.valid_gaps(s['gaps_um'])), ('lanes', left*right < 0 and min(abs(left),abs(right)) >= 105000),
        ('visibility', min(a['pixels']) >= 12)) if not ok]


def recount_arm(record, key, start, arm):
    need(set(record) == {'key','motion','wall_ns','replay_ns','replayed'} and record['key'] == key and
         all(type(record[k]) is int and 0 < record[k] < task.WALL_NS for k in ('wall_ns','replay_ns')),
         'control key or budget')
    m = record['motion']
    need(set(m) == {'start','states','commands','halves','raw','signals','sim_us','key'} and m['key'] == key and
         m['start'] == pin(start) and type(m['sim_us']) is int and m['sim_us'] == 28000000 and
         all(valid(m[k]) for k in ('commands','states','raw')) and record['replayed'] == pin(m) and
         type(m['halves']) is list and len(m['halves']) == 2 and all(valid(v) for v in m['halves']),
         'replay commitment mismatch')
    need([v == sha(IDLE) for v in m['halves']] == [arm == 'idle', arm in ('idle','a-only')] and
         (m['commands'] == sha(IDLE*2)) == (arm == 'idle'), 'wrong neutral segment')
    pair = [task.score(m['signals'], start['gaps_um'], j) for j in (0,1)]
    need(all(pair[0][k] == pair[1][k] for k in ('relation20','released20','nominal20','events','safe')) and
         not all(x['strict'] for x in pair), 'order audit inconsistent')
    if arm in ('idle', 'a-only'):
        need(not any(x['strict'] for x in pair), 'negative control accepted')
    if arm == 'idle':
        need(not pair[0]['relation20'] and not any(r[12] for r in m['signals']), 'failed idle control')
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
        need(doc['arms'][0]['motion']['halves'][0] == doc['arms'][2]['motion']['halves'][0],
             'different A prefix under matched interventions')
    status = ('excluded' if excluded else 'ambiguous' if any(x['strict'] for x in wrong) else
              'paired' if all(x['strict'] for x in own) else 'one-sided' if any(x['strict'] for x in own) else 'neither')
    return dict(index=i, graph=g['graph'], status=status, excluded=excluded, own=own, swapped=wrong,
                a_only=scores[2][0] if scores else None, pixels=doc['screens'][0]['pixels'], evidence=pin(scores))


def summary(docs, ids, seal):
    need(type(docs) is list and len(docs) == len(ids) == len(set(ids)), 'partial roster')
    rows = [assess(d, i, seal) for d,i in zip(docs, ids, strict=True)]
    need(len({d['screens'][0]['start']['reset'] for d in docs}) == len(ids), 'repeated reset history')
    eligible = [r['index'] for r in rows if r['status'] == 'paired']
    def counts(kind):
        readings = [x for r in rows for x in r[kind]]
        return {k:sum(x[k] for x in readings) for k in
                ('relation20','nominal20','released20','premature','ordered','lost_first','low_impact','strict')}
    jobs = [task.generate(i,j)[0] for i in eligible for j in (0,1)]
    return dict(plan=seal, records=pin(docs), judgments=pin(rows), eligible=eligible, designs=len(rows),
                status=dict(Counter(r['status'] for r in rows)), controls=sum(len(d['arms']) for d in docs),
                own=counts('own'), swapped=counts('swapped'), qualified_requests=len(jobs),
                graphs=len({j['graph'] for j in jobs}), ordered_meanings=len({tuple(j['semantic']) for j in jobs}),
                a_only_ready=sum(bool(r['a_only'] and r['a_only']['first_ready']) for r in rows), policy_runs=0)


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
