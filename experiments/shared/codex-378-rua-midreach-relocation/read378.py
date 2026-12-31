"""Offline crossed-branch reader. Raw offsets are retained, never charged to the robot."""
import argparse
from collections import Counter
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PREV = HERE.parent/'codex-373-atlas-distractor-alignment'
sys.path[:0] = [str(ROOT/'scripts'), str(PREV)]
import vla_diag_rua_midreach as task
import read373 as prior
from read373 import encode, need, pin, read, save, sha
from plan367 import valid

PILOT = (0, 14)
PHASES = dict(pilot=PILOT, tail=tuple(k for k in task.INDICES if k not in PILOT))
PARENT = '8bbd9e20c11c099931a2dacba7db2dbee89e10c33e8bf8709b1aa7293bb37bc1'
N, LIMIT = task.scene.TICKS, task.scene.WALL_NS


def group(i):
    a, b = [task.generate(i, role)[0] for role in (0, 1)]
    need(all(a[k] == b[k] for k in ('index', 'graph', 'items', 'zones_mm', 'seed', 'atoms')) and
         a['semantic'] == b['semantic'][::-1], 'role changes scene')
    req = [a['request'], b['request']]
    arms = []
    for event in task.EVENTS:
        for role, tool in [(j, t) for j in (0, 1) for t in task.TOOLS] + [(0, 'idle')]:
            key = pin([task.VERSION, req, event, role, tool, task.shift(i, event)])
            arms.append(dict(event=event, role=role, tool=tool, key=key))
    return dict(index=i, seed=a['seed'], graph=a['graph'], requests=req, arms=arms)


def plan():
    need(prior.lock() == PARENT, 'previous generator or physics drift')
    groups = [group(i) for i in task.INDICES]
    keys = [k for g in groups for k in [*g['requests'], *(a['key'] for a in g['arms'])]]
    old = [r for path in (PREV, prior.PREV) for r in read(path/'plan.json')['groups']]
    need(len(keys) == len(set(keys)) == 136 and len({g['seed'] for g in groups}) == 8 and
         {g['graph'] for g in groups} == {g['graph'] for g in read(PREV/'plan.json')['groups']} and
         not {g['seed'] for g in groups}.intersection(g['seed'] for g in old) and
         not set(keys).intersection(k for g in old for k in g['keys'] + g['requests']), 'duplicate keys')
    paths = [Path(task.__file__), Path(__file__), HERE/'run378.py']
    return dict(version=task.VERSION, parent=PARENT, groups=groups, phases={k:list(v) for k,v in PHASES.items()},
                hz=20, ticks=N, wall_ns=LIMIT, offset_um=task.SHIFT_UM, captures=[task.BEFORE, task.RETURN],
                sources={p.relative_to(ROOT).as_posix():sha(p.read_bytes().replace(b'\r\n', b'\n')) for p in paths})


def lock():
    doc = plan()
    need(encode(doc) == encode(read(HERE/'plan.json')), 'source or manifest drift')
    return pin(doc)


def check_arm(r, arm, i, start):
    m, tr, key = r['motion'], r['trace'], arm['key']
    need(set(r) == {'motion', 'trace', 'key', 'replayed', 'wall_ns', 'replay_ns', 'images', 'capture_ns'} and
         r['key'] == key == m['key'] and m['start'] == pin(start) and r['replayed'] == pin([m,tr]) and
         all(type(r[k]) is int and 0 < r[k] < LIMIT for k in ('wall_ns','replay_ns')), 'unverified control')
    need(set(m) == {'start','key','signals','commands','states','raw','sim_us'} and
         type(m['sim_us']) is int and m['sim_us'] == 14000000 and
         all(valid(m[k]) for k in ('states','commands','raw')), 'wrong physics ledger')
    idle = arm['tool'] == 'idle'
    n = 0 if idle else 2
    need(type(r['images']) is list and type(r['capture_ns']) is list and
         len(r['images']) == len(r['capture_ns']) == n and all(valid(v) for v in r['images']) and
         all(type(v) is int and v > 0 for v in r['capture_ns']) and sum(r['capture_ns']) < r['wall_ns'] and
         (m['commands'] == prior.old.audit.IDLE) == idle, 'wrong images, clocks or idle tape')
    need(set(tr) == {'offset_um','event_pre','event_post','resume','first12','first16','command17'} and
         encode(tr['offset_um']) == encode(task.shift(i,arm['event'])) and
         all(valid(v) for k,v in tr.items() if k != 'offset_um') and
         (tr['event_pre'] == tr['event_post']) == (arm['event'] == 'sham'), 'wrong event')
    scores = task.judge(m['signals'], i, arm['event'], start['gap_um'])
    need(scores[0]['relation20'] == scores[1]['relation20'], 'role changes alignment')
    if idle:
        need(all(not s['relation20'] and s['first_touch'] is None and not s['low_impact'] for s in scores),
             'static false positive')
    return scores


def prefix(r, t):
    tr = r['trace']
    first = [tr['event_pre'], tr['first12'], r['images'][:1], r['motion']['signals'][:task.BEFORE]]
    if t == task.BEFORE:
        return pin(first)
    need(t == task.RETURN, 'wrong decision time')
    return pin([first, tr['event_post'], tr['resume'], tr['first16'], r['images'], r['motion']['signals'][:t]])


def assess(doc, i, seal):
    g = group(i)
    need(set(doc) == {'index','plan','screens','arms'} and doc['plan'] == seal and
         type(doc['index']) is int and doc['index'] == i, 'wrong scene')
    excluded = prior.screen(doc['screens'])
    rows = doc['arms']
    need(type(rows) is list and len(rows) == (0 if excluded else len(g['arms'])), 'partial panel')
    if excluded:
        return dict(index=i, excluded=excluded, pairs=[])
    start = doc['screens'][0]['start']
    by, pre, scores = {}, {0:set(),1:set(),'idle':set()}, {}
    for r, a in zip(rows, g['arms'], strict=True):
        event, role, tool = a['event'], a['role'], a['tool']
        scores[event,role,tool] = check_arm(r, a, i, start)
        pre[role if tool != 'idle' else 'idle'].add(prefix(r, task.BEFORE))
        by[event,role,tool] = r
    need(all(len(v) == 1 for v in pre.values()), 'different approach before relocation')
    pairs = []
    for role in (0, 1):
        for event in task.EVENTS:
            keys = [(event,role,t) for t in task.TOOLS]
            left, right = [by[k] for k in keys]
            h = prefix(left, task.RETURN)
            need(h == prefix(right, task.RETURN) and left['motion']['commands'] != right['motion']['commands']
                 and left['trace']['command17'] != right['trace']['command17'], 'unmatched or fake branch')
            own = [scores[k][role] for k in keys]
            strict = [s['strict'] for s in own]
            pairs.append(dict(index=i, role=role, event=event, condition=task.condition(event,role),
                              prefix=h, images=left['images'], strict=strict, outcome=task.contrast(*strict),
                              low_impact=[s['low_impact'] for s in own], other=[scores[k][1-role]['strict'] for k in keys],
                              first_target=[s['first_target'] for s in own], results=pin([scores[k] for k in keys])))
    return dict(index=i, excluded=[], pairs=pairs)


def summary(docs, indices, seal):
    need(len(docs) == len(set(indices)) == len(indices) and
         len({d['screens'][0]['start']['reset'] for d in docs}) == len(docs), 'missing or repeated reset')
    groups = [assess(d,i,seal) for d,i in zip(docs,indices,strict=True)]
    pairs = [p for g in groups for p in g['pairs']]
    complete = [g['index'] for g in groups if g['pairs'] and all(any(p['strict']) for p in g['pairs'])]
    split = {p['event'] for p in pairs if sum(p['strict']) == 1}
    crossed = sum(sum(p['other']) for p in pairs)
    by = {}
    for name in ('sham','target','reference'):
        part = [p for p in pairs if p['condition'] == name]
        by[name] = {k:[sum(p[k][j] for p in part) for j in (0,1)] for k in ('strict','low_impact')}
        by[name].update(n=len(part), contrast=dict(Counter(p['outcome'] for p in part)))
    return dict(plan=seal, records=pin(docs), groups=groups, counts=by, feasible_all=complete, crossed=crossed,
                cases=len(pairs), controls=sum(len(d['arms']) for d in docs),
                gate=bool(complete and {'a','b'} <= split and crossed == 0))


@lru_cache(None)
def verify(phase):
    doc = read(HERE/(phase+'.json.gz'))
    need(set(doc) == {'records','summary'} and encode(doc['summary']) ==
         encode(summary(doc['records'],PHASES[phase],lock())), 'phase drift')
    return doc


def permit(phase):
    pilot = verify('pilot') if phase == 'tail' else None
    need(not pilot or pilot['summary']['gate'], 'pilot did not pass')
    return dict(plan=lock(), phase=phase, pilot=pin(pilot) if pilot else None,
                groups=[group(i) for i in PHASES[phase]])


def collect():
    permit('tail')
    docs = [r for p in PHASES for r in verify(p)['records']]
    return summary(sorted(docs,key=lambda r:r['index']),task.INDICES,lock())


def syntax():
    from importlib.metadata import version
    from runpy import run_path
    from tempfile import TemporaryDirectory
    need(all(version(k)==v for k,v in prior.STACK.items()), 'parser drift')
    parse = run_path(str(prior.parent.PARSER))['robosuite_parse_problem']
    marks = set()
    with TemporaryDirectory() as tmp:
        for i in task.INDICES:
            for j in (0,1):
                job,text = task.generate(i,j)
                path = Path(tmp)/(job['bddl']+'.bddl')
                path.write_bytes(text.encode())
                prior.check_spec(job,parse(str(path)))
                marks.add(job['bddl'])
    need(len(marks)==16 and not {'mujoco','robosuite','torch'}&set(sys.modules),'unexpected parser')
    print('syntax', len(marks), pin(sorted(marks)))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--freeze', action='store_true')
    mode.add_argument('--syntax', action='store_true')
    mode.add_argument('--release', choices=PHASES)
    mode.add_argument('--verify', choices=PHASES)
    mode.add_argument('--collect', action='store_true')
    opt = cli.parse_args()
    if opt.syntax:
        syntax()
    elif opt.release:
        need(not (HERE/(opt.release+'.json.gz')).exists() and not (HERE/'tail.json.gz').exists(), 'closed')
        order = permit(opt.release)
        save(HERE/'release.json',order)
        print('release',pin(order))
    elif opt.verify or opt.collect:
        obj = collect() if opt.collect else verify(opt.verify)['summary']
        print('summary',pin(obj),{k:v for k,v in obj.items() if k!='groups'})
        if opt.verify:
            print('phase',pin(verify(opt.verify)))
    else:
        if opt.freeze:
            save(HERE/'plan.json', plan())
        print('plan',lock())
