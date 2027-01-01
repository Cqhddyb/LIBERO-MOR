"""Portable evaluator-side export and strict process rejudging. No simulator or policy imports."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import vla_diag_atlas_contact_count as contact
import vla_diag_atlas_lift_return as lift
from vla_diag_atlas import canonical

VERSION = 'atlas-process-quartets-v1'
PANELS = {'410':contact, '438':lift}
CLEARANCE = {'410':'highest of two initial candidate collision tops', '438':'highest of all three initial collision tops'}


def need(ok, why):
    if not ok:
        raise ValueError(why)


def pin(x):
    return sha256(canonical(x).encode('ascii')).hexdigest()


def valid(x):
    return type(x) is str and len(x) == 64 and all(c in '0123456789abcdef' for c in x)


def read(path, expected):
    def unique(fields):
        result = dict(fields)
        need(len(result) == len(fields), 'duplicate JSON key')
        return result
    x = json.loads(path.read_bytes(), object_pairs_hook=unique)
    need(valid(expected) and pin(x) == expected, 'wrong external commitment')
    return x


def entry(panel, index, screen):
    need(panel in PANELS and valid(screen), 'unknown panel or missing screen')
    tool = PANELS[panel]
    rows = [tool.generate(index, j) for j in range(4)]
    jobs = [x[0] for x in rows]
    bare = [text.replace('  (:language '+job['instruction']+')\n', '') for job, text in rows]
    need(len(set(bare)) == 1 and '(:language' not in bare[0] and
         len({job['instruction'] for job in jobs}) == len({job['request'] for job in jobs}) == 4 and
         all(sha256(text.encode()).hexdigest() == job['bddl'] for job, text in rows), 'not matched')
    return dict(id=f'{panel}-{index:02d}', panel=panel, index=index, surface=jobs[0]['room'],
                seed=jobs[0]['seed'], items=jobs[0]['items'], screen=screen, clearance=CLEARANCE[panel],
                jobs=[dict(role=j, request=job['request'], bddl=job['bddl'], instruction=job['instruction'],
                           meaning=job['semantic']) for j, job in enumerate(jobs)])


def validate(cat):
    need(set(cat) == {'version', 'qualifications', 'groups'} and cat['version'] == VERSION and
         set(cat['qualifications']) == set(PANELS) and all(map(valid, cat['qualifications'].values())), 'bad catalog')
    groups = {}
    requests, screens, seeds = set(), set(), set()
    for g in cat['groups']:
        key = g['id']
        need(key not in groups and canonical(g) == canonical(entry(g['panel'], g['index'], g['screen'])) and
             g['screen'] not in screens and g['seed'] not in seeds, 'duplicate group or changed task')
        groups[key] = g
        screens.add(g['screen'])
        seeds.add(g['seed'])
        requests.update(j['request'] for j in g['jobs'])
    need(len(requests) == 4*len(groups) and list(groups) == sorted(groups) and
         {g['panel'] for g in groups.values()} == set(PANELS), 'aliased or missing groups')
    return groups


def binding(g, role):
    job = g['jobs'][role]
    return dict(id=g['id'], role=role, request=job['request'], bddl=job['bddl'], seed=g['seed'], screen=g['screen'])


def export(g, out):
    out.mkdir(exist_ok=False)
    for j in range(4):
        _, text = PANELS[g['panel']].generate(g['index'], j)
        with (out/f'{j}.bddl').open('xb') as f:
            f.write(text.encode())
    with (out/'bindings.json').open('xb') as f:
        f.write((canonical([binding(g, j) for j in range(4)])+'\n').encode('ascii'))


def rejudge(g, signals):
    scores = [PANELS[g['panel']].score(signals, j) for j in range(4)]
    passed = [k for k, grade in enumerate(scores) if grade['strict']]
    need(len(passed) <= 1, 'conflicting strict outcomes')
    return scores, passed[0] if passed else None


def score(cat, g, actor, receipt):
    need(valid(actor) and set(receipt) == {'catalog', 'group', 'actor', 'rows'} and receipt['catalog'] == pin(cat)
         and receipt['group'] == g['id'] and receipt['actor'] == actor and type(receipt['rows']) is list and
         len(receipt['rows']) == 4 and validate(cat).get(g['id']) == g, 'not a complete quartet for this actor')
    rows = []
    for j, r in enumerate(receipt['rows']):
        need(set(r) == {'binding', 'actor', 'signals', 'sim_us'} and r['actor'] == actor and
             canonical(r['binding']) == canonical(binding(g, j)) and type(r['sim_us']) is int and r['sim_us'] == 14000000,
             'bad clock, actor, request or handover')
        all_grades, k = rejudge(g, r['signals'])
        rows.append(dict(role=j, completed=k, assigned=all_grades[j]))
    return dict(group=g['id'], actor=actor, input=pin(receipt), strict=sum(r['assigned']['strict'] for r in rows),
                nominal20=sum(r['assigned']['nominal20'] for r in rows), denominator=4, rows=rows,
                physical_replay_verified=False, certified=False)


def example(cat, g, doc):
    # One negative control rejudged four ways is still only one execution.
    need(set(doc) == {'qualification', 'active', 'stationary'} and doc['qualification'] == cat['qualifications'][g['panel']],
         'example source mismatch')
    batch, idle = doc['active'], doc['stationary']
    need(set(idle) == {'binding', 'sim_us', 'signals'} and
         canonical(idle['binding']) == canonical(binding(g, 0)) and type(idle['sim_us']) is int and
         idle['sim_us'] == 14000000, 'wrong example')
    positive = score(cat, g, pin(['qualification', doc['qualification']]), batch)
    controls, k = rejudge(g, idle['signals'])
    need(positive['strict'] == 4 and k is None, 'failed example')
    return dict(group=g['id'], qualification_not_policy=True, active_executions=4,
                achieved=[r['completed'] for r in positive['rows']], idle_executions=1,
                idle_nominal20=controls[0]['nominal20'], idle_strict_any=k is not None)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--catalog', type=Path, default=HERE/'catalog.json')
    cli.add_argument('--pin', required=True)
    subs = cli.add_subparsers(dest='op', required=True)
    subs.add_parser('list')
    f = subs.add_parser('export')
    f.add_argument('group')
    f.add_argument('out', type=Path)
    for command in ('example', 'score'):
        sub = subs.add_parser(command)
        sub.add_argument('group')
        sub.add_argument('file', type=Path)
        sub.add_argument('seal')
        if command == 'score':
            sub.add_argument('actor')
    a = cli.parse_args()
    cat = read(a.catalog, a.pin)
    groups = validate(cat)
    if a.op == 'list':
        print(canonical(list(groups)))
    else:
        need(a.group in groups, 'unqualified group')
        g = groups[a.group]
        if a.op == 'export':
            export(g, a.out)
        elif a.op == 'example':
            print(canonical(example(cat, g, read(a.file, a.seal))))
        else:
            print(canonical(score(cat, g, a.actor, read(a.file, a.seal))))
