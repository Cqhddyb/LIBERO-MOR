"""Compile relational carry quartets and verify public one-shot evidence without simulation."""
import argparse
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(ROOT/'scripts')]
import vla_diag_atlas_relational_carry as task
from vla_diag_contact_host import ref
from vla_diag_pair_host import canonical, digest, host_pin, need, read, save, source, valid

LIFT = HERE.parent/'codex-438-atlas-lift-return'
sys.path.insert(0, str(LIFT))
ARMS = ['a-toward', 'a-away', 'b-toward', 'b-away', 'vertical', 'idle']
PILOT = [1, 6, 8, 15]
PHASES = dict(pilot=PILOT, rest=[i for i in range(16) if i not in PILOT])
RULE = 'relative-horizontal-out-and-back-v1'


def group(index):
    entries = [task.generate(index, j) for j in range(4)]
    a = entries[0][0]
    need(len({text.replace(job['instruction'], '') for job, text in entries}) == 1 and
         len({job['instruction'] for job, _ in entries}) == 4 and
         all(job['semantic'] == ['carry_return', a['items'][j//2], task.DIRECTIONS[j%2], a['items'][1-j//2]]
             and job['seed'] == a['seed']
             for j, (job, _) in enumerate(entries)), 'not a matched language crossing')
    ids = [job['request'] for job, _ in entries]
    return dict(index=index, seed=a['seed'], graph=[a['room'], *sorted(a['items'])], requests=ids,
                bddl=[j['bddl'] for j, _ in entries], keys=[digest([RULE, ids, arm]) for arm in ARMS])


def design():
    files = [Path(__file__), HERE/'control475.py', LIFT/'control438.py', LIFT/'lift438.py',
             ROOT/'scripts/vla_diag_atlas.py', Path(task.__file__), Path(ref.__file__), Path(ref.task.__file__),
             ROOT/'scripts/vla_diag_contact_host.py']
    assets = ROOT/'libero/libero/assets'
    for a, b in task.PAIRS:
        files.extend(assets/'stable_hope_objects'/name/(name+'.xml') for name in (a, b))
    files.append(assets/'stable_hope_objects/popcorn/popcorn.xml')
    groups = [group(i) for i in range(len(task.STARTS))]
    need(len(groups) == len({g['seed'] for g in groups}) == 16 and
         len({tuple(g['graph']) for g in groups}) == 8 and
         len({x for g in groups for x in g['requests']+g['keys']+g['bddl']}) == 16*14, 'alias')
    return dict(version=task.VERSION, rule=RULE, host=host_pin(), arms=ARMS, groups=groups, phases=PHASES,
                hz=20, wall_ns=task.WALL_NS, ticks=task.TICKS,
                sources={f.relative_to(ROOT).as_posix(): source(f) for f in files})


def syntax():
    import runpy
    from tempfile import TemporaryDirectory
    import vla_diag_atlas_process_coverage as old
    book, card = old.old.load()
    need(old.old.pin(card) == old.BASE, 'wrong panel')
    rows = book['rows']+old.expand('contacts', old.rua.catalog('contacts'))
    import lift438
    prior = lift438.locked()
    groups = [i for phase in lift438.PHASES for i in lift438.check(prior, phase)['eligible']]
    need(sorted(groups) == list(range(16)), 'wrong lift census')
    for i in groups:
        for j in range(4):
            item, text = lift438.task.generate(i, j)
            rows.append(dict(item, **old.fields(text, item['instruction'])))
    need(len(rows) == 2376, 'wrong reference size')
    parse = runpy.run_path(str(ref.parent.PARSER))['robosuite_parse_problem']
    physical, meanings = set(), set()
    with TemporaryDirectory() as tmp:
        for g in design()['groups']:
            need(all(r['seed'] != g['seed'] and r['request'] not in g['requests'] and
                     sorted(r['items']) != g['graph'][1:] for r in rows), 'previous inventory, seed or request')
            for j in range(4):
                job, text = task.generate(g['index'], j)
                path = Path(tmp)/(job['request']+'.bddl')
                path.write_bytes(text.encode())
                ref.check_spec(job, parse(str(path)))
                physical.add(old.fields(text, job['instruction'])['physical'])
                meanings.add(tuple(job['semantic']))
    need(len(physical) == 16 and len(meanings) == 8 and not physical & {r['physical'] for r in rows} and
         not {'libero', 'mujoco', 'robosuite', 'torch'} & set(sys.modules), 'alias or simulator import')
    print('64 BDDL, 16 physical prefixes, 8 meanings; disjoint from 2376 previous requests')


def locked():
    p = design()
    need(canonical(p) == canonical(read(HERE/'plan.json')), 'drift')
    return p


def release(p, phase):
    prior = None
    if phase == 'rest':
        first = check(p, 'pilot')
        need(len(first['eligible']) >= 2, 'pilot gate')
        prior = digest(first)
    return dict(plan=digest(p), phase=phase, previous=prior, groups=PHASES[phase])


def grades(unit, key, start, idle):
    m = unit['motion']
    need(set(unit) == {'motion', 'wall_ns', 'replay_ns', 'replayed'} and
         set(m) == {'states', 'raw', 'commands', 'key', 'signals', 'start', 'sim_us'} and
         unit['replayed'] == digest(m) and m['start'] == digest(start) and m['key'] == key and
         type(m['sim_us']) is int and m['sim_us'] == 14000000 and (m['commands'] == ref.IDLE) == idle and
         all(valid(m[k]) for k in ('commands', 'states', 'raw')) and
         all(type(unit[k]) is int and 0 < unit[k] < task.WALL_NS for k in ('wall_ns', 'replay_ns')),
         'bad control or replay')
    return [task.score(m['signals'], j, start['line_um']) for j in range(4)]


def assess(p, phase, doc):
    ticket = release(p, phase)
    need(ticket == read(HERE/(phase+'.release.json')) and set(doc) == {'groups', 'release'} and
         doc['release'] == digest(ticket), 'bad release')
    result = []
    for i, record in zip(ticket['groups'], doc['groups'], strict=True):
        spec = p['groups'][i]
        screens, units = record['screens'], record['units']
        failed = ref.screen(screens)
        line = screens[0]['start']['line_um']
        task.axis(line, 0)
        need(set(record) == {'index', 'screens', 'units'} and record['index'] == i and
             len(units) == (0 if failed else 6), 'missing arm or screen bypass')
        table = [grades(u, spec['keys'][j], screens[0]['start'], j == 5) for j, u in enumerate(units)]
        matrix = [[x['strict'] for x in row] for row in table]
        tolerant = [[x['tolerant'] for x in row] for row in table]
        vertical = None
        if table:
            need(len({u['motion']['commands'] for u in units}) == 6, 'aliased controls')
            vertical = task.vertical_witness(units[4]['motion']['signals'], line)
        ok = (matrix == [[j == k for k in range(4)] for j in range(6)] and
              not any(any(row) for row in tolerant[4:]) and vertical['strict'])
        result.append(dict(index=i, eligible=ok, screen=screens[0], excluded=failed, matrix=matrix,
                           tolerant=tolerant, vertical=vertical, nominal=[r[0]['nominal20'] for r in table],
                           own=[r[j] for j, r in enumerate(table[:4])]))
    need(len({digest(g['screen']) for g in result}) == len(result), 'same screen twice')
    n = sum(len(r['matrix']) for r in result)
    return dict(eligible=[r['index'] for r in result if r['eligible']], groups=result,
                executions=n, replays=n, ticks=280*n, policy_score=None, evidence=digest(doc))


def check(p, phase):
    raw = gzip.decompress((HERE/(phase+'.json.gz')).read_bytes())
    doc = json.loads(raw)
    need(raw == (canonical(doc)+'\n').encode('ascii'), 'noncanonical input')
    report = assess(p, phase, doc)
    need(read(HERE/(phase+'.seal.json')) == dict(evidence=digest(doc), report=digest(report)), 'seal mismatch')
    return report


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    how = cli.add_mutually_exclusive_group(required=True)
    how.add_argument('--syntax', action='store_true')
    how.add_argument('--freeze', action='store_true')
    how.add_argument('--release', choices=PHASES)
    how.add_argument('--verify', choices=PHASES)
    args = cli.parse_args()
    if args.syntax:
        syntax()
    else:
        if args.freeze:
            save(HERE/'plan.json', design())
        plan = locked()
        print('plan', digest(plan))
        if args.release:
            order = release(plan, args.release)
            save(HERE/(args.release+'.release.json'), order)
            print('proposed release', digest(order))
        if args.verify:
            r = check(plan, args.verify)
            print('eligible', r['eligible'], 'executions', r['executions'], 'no policy score', digest(r))
